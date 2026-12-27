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
  function pairWords(q,keys) {
    try { q=editMembers(q.normalize("NFKC").replace(/’/g,"'"),keys); }
    catch(e) { if(e instanceof ListError) return null; throw e; }
    const words=references(q).split(new RegExp(data.pairReset,"i")).pop();
    for(const [,left,right] of words.matchAll(new RegExp(data.spoken.pairChoice,"gi"))) {
      if([left,right].every(t=>keys.has(t.toLowerCase()) || t.includes("_") ||
          (t.length>1 && /[A-Z]/.test(t) && t===t.toUpperCase()))) return null;
    }
    return words;
  }
  function namedPair(q) {
    const keys = new Map(Object.entries(board.pairKeys));
    if (keys.get("ground") === "GND")
      for (const alias of ["接地","地网","地线","地"]) keys.set(alias,"GND");
    const text = (pairWords(q,keys)||"").toLowerCase();
    const tokens = text.match(/[a-z0-9_+-]+|接地|地网|地线|地|屏蔽网|屏蔽线/g) || [];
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
    const words=pairWords(q,keys);
    if(words===null) return "无法唯一确定更正后的网名，请写出要查询的两个不同网络。";
    for(const [,a,b] of words.matchAll(new RegExp(data.netPair,"gi"))) {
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
    checkOwners(expanded(references(q)),pins);
    if (speech.reference.test(words)) return null;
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
  const join=data.spoken.join;
  const namedNet = data.signalForms.map(([pattern])=>new RegExp("^"+pattern+"$","i"));
  const isPin = new RegExp("^"+data.pad+"$","i");
  const isPadList = new RegExp("^"+data.padList+"$","i");
  const isStep = new RegExp("^"+data.selector.guards.CODE+"$");
  const rewrites=data.rewrites.map(([pattern,to])=>[new RegExp(pattern,"gi"),to]);
  const speech=Object.fromEntries(Object.entries(data.spoken).map(([k,p])=>[k,new RegExp(p,"i")]));
  function spoken(text) {
    text=text.replace(/ +/g," ");
    for (const [from,to] of rewrites) text=text.replace(from,to);
    return text.trim();
  }
  function numberOf(n) {
    return data.numbers[n.toLowerCase()]||n.toLowerCase().replace(/(st|nd|rd|th)$/,"");
  }
  // Only the lookup is narrowed. The model and safety checks see the original question.
  const subjectRules=Object.fromEntries(Object.entries(data.subject).map(
    ([k,p])=>[k,new RegExp(p,["pair","label"].includes(k)?"":"i")]));
  const subjectMatches=(key,s)=>[...s.matchAll(new RegExp(subjectRules[key].source,subjectRules[key].flags+"g"))];
  const subjectKind=s=>subjectRules.step.test(s)?"step":s.includes(".") || subjectRules.pin.test(s)?"pad":"owner";
  const subjectEnd=m=>m.index+m[0].length;
  function subjectTerms(text) {
    const terms=subjectMatches("term",text);
    for (const m of subjectMatches("label",text))
      if (!terms.some(t=>t.index<subjectEnd(m) && subjectEnd(t)>m.index)) terms.push(m);
    return terms.sort((a,b)=>a.index-b.index);
  }
  function subjectRole(s) {
    if (subjectRules.name.test(s)) return subjectKind(s);
    return subjectRules.pin.test(s)?"pin":"net";
  }
  function subjectKey(s) {
    if (subjectRole(s)==="step") {
      const compact=s.toLowerCase().replace(/[ #]/g,"");
      return compact[0]+compact.slice(1).padStart(3,"0");
    }
    const pin=subjectRules.pin.exec(s), owner=subjectRules.owner.exec(s);
    if (pin) {
      const digit=new RegExp(data.pinGroups.digit,"i").exec(pin[0]);
      if (digit) return (owner?owner[0].toLowerCase():"")+"."+numberOf(digit[0]);
    }
    return s.toLowerCase();
  }
  const subjectJoined=(s,a,b)=>subjectRules.slotJoin.test(s.slice(subjectEnd(a),b.index));
  // A written list has its own order. No board positions, net guesses or
  // arithmetic on pin numbers are used to interpret a change of mind.
  class ListError extends Error {}
  function listedContacts(text) {
    const owner=subjectRules.owner.exec(text);
    if(!owner) return text;
    const unit=pinRules.slots.exec(text);
    if(!unit) return text;
    const [a,b]=[owner,unit].sort((x,y)=>x.index-y.index);
    if(subjectEnd(a)>b.index || subjectRules.memberPad.test(text.slice(0,a.index)) ||
       !subjectRules.attach.test(text.slice(subjectEnd(a),b.index))) return text;
    const nums=pinMatches("digit",unit[0]).map(m=>numberOf(m[0]));
    if(nums.length<2) return text;
    return text.slice(0,a.index)+nums.map(n=>owner[0]+"."+n).join("、")+text.slice(subjectEnd(b));
  }
  function editMembers(text,nets=null) {
    const r=subjectRules;
    if(!r.memberCue.test(text) || /[\x01\x02]/.test(text) || (!nets && r.stepToken.test(text))) return text;
    const original=text;
    text=text.replace(/ +/g," ");
    if(!nets) text=listedContacts(text);
    const key=value=>nets?.get(value.toLowerCase()) || value.toLowerCase();
    const literal=s=>!nets || nets.has(s.toLowerCase()) ||
      (s.length>1 && /[A-Z]/.test(s) && s.toUpperCase()===s);
    const pattern=nets?"memberNet":"memberPad";
    const tokens=subjectMatches(pattern,text).filter(m=>literal(m[0]));
    let count=1;
    while(count<tokens.length && subjectJoined(text,tokens[count-1],tokens[count])) count++;
    if(count<2 || (nets && count!==2)) return original;
    const group=tokens.slice(0,count);
    let members=group.map(m=>m[0]);
    const fail=()=>{throw new ListError("更正后的焊盘或网名不明确，请按顺序写出要保留的完整列表。");};
    const identifiers=[];
    const tail=text.slice(subjectEnd(group[count-1])).replace(new RegExp(data.subject[pattern],"gi"),s=>{
      if(!literal(s)) return s;
      identifiers.push(s);
      return "\x01"+(identifiers.length-1)+"\x02";
    });
    const name=s=>identifiers[Number(s.slice(1,-1))];
    function position(item,aside=false) {
      const rank=r.memberRank.exec(item), token=r.memberID.exec(item), size=members.length;
      if(rank) {
        if(size<2 || (size!==2 && r.memberPairRank.test(item)) || r.memberStepRank.test(item) ||
           (nets?r.memberPadRank:r.memberNetRank).test(item)) fail();
        let index;
        if(r.memberMiddle.test(item)) {
          if(size%2===0) fail();
          index=Math.floor(size/2);
        } else {
          index=["First","Second","Third"].findIndex(k=>r["memberRank"+k].test(item));
          if(index<0) index=size-1;
        }
        if(index>=size || token && key(name(token[0]))!==key(members[index])) fail();
        return index;
      }
      const found=members.map((val,j)=>key(val)===key(name(token[0]))?j:-1).filter(i=>i>=0);
      if(!found.length && aside) return null;
      if(found.length!==1) fail();
      return found[0];
    }
    const edits=subjectMatches("memberEdit",tail);
    const retained=new Set();
    let pieces="",end=0,swapped=false;
    for(const edit of edits) {
      const [,verb,targets,mistake,via,other,suffix]=edit.map(s=>s||"");
      const drop=r.memberDrop.test(suffix||verb),keep=r.memberKeep.test(suffix||verb);
      let reverse=r.memberReverse.test(via);
      if(r.memberAs.test(via)) {
        if(!verb || via.toLowerCase()==="as" && !r.memberMisread.test(verb)) continue;
        reverse=r.memberMisread.test(verb);
      }
      const link=r.memberLink.test(via);
      if(link && r.memberReset.test(verb)) continue;
      const swap=via && (verb || mistake || r.memberSwap.test(via) || reverse ||
        swapped && link && r.memberContinue.test(edit[0]));
      if(!(swap||drop||keep)) continue;
      if(new Set(members.map(key)).size!==members.length || r.memberInvalid.test(tail)) fail();
      const items=subjectMatches("memberItem",targets).map(m=>m[0]);
      if(swap) {
        if(items.length!==1 || keep) fail();
        const [old,fresh]=reverse?[other,items[0]]:[items[0],other];
        if(r.memberID.exec(fresh)?.[0]!==fresh) fail();
        const index=position(old);
        if(retained.has(key(members[index])) || members.some((v,j)=>j!==index && key(v)===key(name(fresh)))) fail();
        members[index]=name(fresh);
        swapped=true;
      } else {
        const slots=items.map(item=>position(item,r.memberAside.test(verb)));
        if(slots.includes(null)) {
          if(slots.length>1) fail();
          continue;
        }
        if(new Set(slots).size!==slots.length) fail();
        if(keep) for(const j of slots) retained.add(key(members[j]));
        if(drop || r.memberOnly.test(edit[0]) || (verb && edits.length===1)) {
          members=members.filter((v,j)=>slots.includes(j)!==drop);
          if(!members.length || [...retained].some(v=>!members.map(key).includes(v))) fail();
        }
      }
      pieces+=tail.slice(end,edit.index).replace(r.memberRepairLead,"")+", ";
      end=subjectEnd(edit);
    }
    let rest=pieces+tail.slice(end);
    if(r.memberIncomplete.test(rest)) fail();
    if(!end) return original;
    const repeats=subjectMatches("memberID",rest).map(m=>key(name(m[0])));
    const active=members.map(key), same=arr=>repeats.length===arr.length && repeats.every((v,j)=>v===arr[j]);
    if(repeats.length && !same(active) && !(nets && same(active.reverse()))) fail();
    rest=rest.replace(new RegExp(data.subject.memberID,"g"),name);
    if(!nets) rest=rest.replace(new RegExp(data.subject.memberRecap,"gi")," ");
    let head=text.slice(0,group[0].index);
    if(repeats.length && !nets) return head+rest;
    for(const [i,value] of members.entries()) {
      if(i) head+=text.slice(subjectEnd(group[i-1]),group[i].index);
      head+=value;
    }
    return head+rest;
  }
  const subjectBefore=(s,m)=>s.slice(0,m.index+Number(subjectRules.cut.test(m[0]))).trimEnd();
  function subjectSplice(base,rest) {
    const r=subjectRules;
    if (base && rest && r.cut.test(base.slice(-1)) && r.cut.test(rest)) {
      if (r.weakCut.test(base.slice(-1))) base=base.slice(0,-1);
      else rest=rest.slice(1);
    }
    return (base+rest).trim();
  }
  function subjectRepair(text) {
    const r=subjectRules;
    if (!r.repairCue.test(text)) return text;
    const terms=subjectTerms(text);
    for (const [i,current] of terms.entries()) {
      const before=text.slice(0,current.index), after=text.slice(subjectEnd(current));
      if (i) {
        let old=terms[i-1], replacement=current;
        const lead=text.slice(0,old.index), gap=text.slice(subjectEnd(old),current.index);
        const read=r.asWrong.test(gap) && r.retract.exec(lead);
        let cmd=r.edit.exec(lead);
        if (read) {
          if (r.unresolved.test(lead) || r.queryTail.test(after))
            throw new Error("更正对象尚不确定，请写出要查的编号或网名。");
          cmd=read;replacement=old;old=current;
        } else if (r.insert.exec(gap)?.index!==0 || r.ordinalOnly.test(old[0])) cmd=null;
        if (cmd) {
          const matches=terms.slice(0,i-1).filter(m=>subjectKey(m[0])===subjectKey(old[0]));
          if (!matches.length && !read && r.source.test(cmd[0].replace(/^[ ,。;.!]+|[ ,。;.!]+$/g,""))) continue;
          if (matches.length>1 || subjectRole(old[0])!==subjectRole(replacement[0]) ||
              (!matches.length && !read && terms.slice(0,i-1).some(t=>subjectRole(t[0])===subjectRole(old[0]))) ||
              (matches.length && terms.slice(0,i-1).some(t=>!matches.includes(t) && subjectKey(t[0])===subjectKey(replacement[0]))))
            throw new Error("更正的对象或新编号不明确，请写出完整的步骤、焊盘或网名列表。");
          const base=subjectBefore(text,cmd), at=matches[0];
          return at ? subjectSplice(base.slice(0,at.index)+replacement[0]+base.slice(subjectEnd(at)),after) :
            (base+" "+replacement[0]+after).trim();
        }
      }
      const verb=r.insert.exec(before);
      if (!verb) continue;
      let head=before.slice(0,verb.index);
      const error=r.slotError.exec(head);
      if (error) head=head.slice(0,error.index);
      const slot=r.ordinal.exec(head);
      if (!slot) continue;
      const lead=head.slice(0,slot.index), cmd=r.edit.exec(lead);
      if (!(error || cmd)) continue;
      const base=cmd?subjectBefore(lead,cmd):lead;
      const members=terms.slice(0,i).filter(m=>subjectRole(m[0])===subjectRole(current[0]));
      const rank=(slot[1]||slot[2]).toLowerCase();
      const index=["first","首","第一","第1"].includes(rank)?0:
        ["second","第二","第2"].includes(rank)?1:["third","第三","第3"].includes(rank)?2:members.length-1;
      if (members.length<2 || index>=members.length ||
          (subjectRole(current[0])==="step" && r.rangeCue.test(base)) ||
          members.some((m,j)=>j && !subjectJoined(text,members[j-1],m)) ||
          new Set(members.map(t=>subjectKey(t[0]))).size!==members.length ||
          members.some((t,j)=>j!==index && subjectKey(t[0])===subjectKey(current[0])))
        throw new Error("不能确定更正的是哪一个对象，请写出完整的步骤、焊盘或网名列表。");
      const at=members[index];
      return subjectSplice(base.slice(0,at.index)+current[0]+base.slice(subjectEnd(at)),after);
    }
    return text;
  }
  function unambiguousSubject(text) {
    const r=subjectRules;
    if (!r.repairCue.test(text)) return text;
    const terms=subjectTerms(text);
    for (let i=1;i<terms.length;i++) {
      const a=terms[i-1], b=terms[i], lead=r.confused.exec(text.slice(0,a.index));
      if (lead && r.mixup.test(text.slice(subjectEnd(a),b.index)) &&
          (/^[\x00-\x7f]+$/.test(lead[0]) || r.mixedTail.test(text.slice(subjectEnd(b)))))
        throw new Error("混淆的两个对象无法唯一确定，请写出要查的编号或网名。");
    }
    return text;
  }
  function omitSubject(text) {
    const r=subjectRules;
    if (!r.omitCue.test(text)) return text;
    const terms=subjectTerms(text);
    for (const obj of terms) {
      const head=text.slice(0,obj.index), tail=text.slice(subjectEnd(obj));
      let cmd=r.dismissOne.exec(head), suffix=r.dismissTail.exec(tail);
      if (!(cmd && suffix)) {cmd=r.leave.exec(head);suffix=r.leftOut.exec(tail)}
      if (!(cmd && suffix)) {
        cmd=null;suffix=r.omitted.exec(tail);
        if (!suffix) continue;
      }
      const role=subjectRole(obj[0]), others=terms.filter(m=>m!==obj && subjectRole(m[0])===role);
      if (role==="pin") {
        const qualified=terms.filter(m=>subjectRole(m[0])==="pad");
        if (qualified.some(m=>subjectKey(m[0]).endsWith(subjectKey(obj[0]))))
          throw new Error("要排除的脚号缺少位号，请写出完整焊盘号。");
        others.push(...qualified);
      }
      if (!others.length || (role==="step" && r.rangeCue.test(text))) continue;
      let base=cmd?subjectBefore(text,cmd):head.trimEnd();
      const rest=text.slice(subjectEnd(obj)+subjectEnd(suffix));
      const prior=others.filter(m=>subjectKey(m[0])===subjectKey(obj[0]));
      if (prior.length) {
        if (prior.length!==1 || others.length===1 || role==="pin")
          throw new Error("排除后无法确定查找范围，请直接列出保留的对象。");
        const at=prior[0], j=others.indexOf(at);
        if (at.index>=base.length) throw new Error("保留和排除的对象重复，请明确查找范围。");
        if (j && subjectJoined(text,others[j-1],at))
          base=base.slice(0,subjectEnd(others[j-1]))+base.slice(subjectEnd(at));
        else if (j+1<others.length && subjectJoined(text,at,others[j+1]))
          base=base.slice(0,at.index)+base.slice(others[j+1].index);
        else throw new Error("排除对象不在明确列表中，请明确查找范围。");
      }
      return subjectSplice(base,rest);
    }
    return text;
  }
  function subjectLimited(rest) {
    if (!subjectRules.limitStart.test(rest)) return false;
    const sentence=rest.split(subjectRules.sentence,1)[0];
    return subjectTerms(sentence).some(t=>subjectRules.limitEnd.test(sentence.slice(subjectEnd(t))));
  }
  function refocusSubject(before,rest) {
    const r=subjectRules;
    if (!r.request.test(before) || r.memory.test(before) || r.mistake.test(before)) return rest;
    const terms=subjectTerms(rest);
    if (!terms.length || !r.bareLead.test(rest.slice(0,terms[0].index)) ||
        !r.bareTail.test(rest.slice(subjectEnd(terms[terms.length-1])))) return rest;
    const role=subjectRole(terms[0][0]), old=subjectTerms(before).filter(m=>subjectRole(m[0])===role);
    if (!old.length || terms.some(m=>subjectRole(m[0])!==role)) return rest;
    for (const [src,items] of [[before,old],[rest,terms]])
      if (items.some((m,j)=>j && !subjectJoined(src,items[j-1],m))) return rest;
    return before.slice(0,old[0].index)+rest.slice(terms[0].index,subjectEnd(terms[terms.length-1]))+
      before.slice(subjectEnd(old[old.length-1]));
  }
  function subjectScope(text) {
    const rules=subjectRules;
    const cuts=subjectMatches("boundary",text);
    for (let i=cuts.length-1;i>=0;--i) {
      const cut=cuts[i], end=cut.index+cut[0].length;
      const before=text.slice(0,cut.index), rest=text.slice(end).trimStart();
      if (!rest || text.slice(0,end).includes("?")) continue;
      const clause=text.slice(end,cuts[i+1]?.index);
      if (rules.pronoun.test(clause)) continue;
      const last=text.slice(i?cuts[i-1].index+cuts[i-1][0].length:0,cut.index);
      const moved=rules.contrast.test(clause) && rules.shifted.test(clause);
      const replaced=rules.historic.test(before) && rules.replace.test(last) && rules.pair.test(clause);
      const relative=rules.relative.test(clause);
      const stated=rules.identify.exec(clause);
      const named=stated && clause.slice(subjectEnd(stated)).trimStart();
      const designated=stated && (rules.term.exec(named)?.index===0 || rules.pair.exec(named)?.index===0);
      const mistake=(rules.mistake.test(last) && !rules.name.test(last)) ||
        (rules.reset.test(last) && rules.directive.test(clause));
      const pairChange=rules.pairChange.test(clause) && rules.pair.test(clause) && rules.pair.test(before);
      const refocused=moved || replaced || relative || rules.focus.test(clause) ||
        designated || mistake || pairChange || subjectLimited(rest);
      if (!(refocused || rules.discarded.test(last))) continue;
      const names=subjectMatches("name",before).map(m=>m[0]);
      if (!names.length && !rules.pair.test(before)) continue;
      if (!(moved || replaced || relative || rules.discarded.test(last) || rules.historic.test(last)) &&
          rules.stepToken.test(before) && !rules.stepToken.test(clause) &&
          (rules.stepScope.test(before) || rules.qualifier.test(clause) ||
           (cut[0]==="," && rules.padFilter.test(clause)))) continue;
      if (rules.name.test(clause) || rules.pair.test(clause)) {
        if (!refocused && i && rules.name.test(last)) {
          const start=cuts[i-1].index+cuts[i-1][0].length;
          if (rules.name.test(text.slice(0,start))) return text.slice(0,start)+" "+rest;
        }
        return refocused?refocusSubject(before,rest):rest;
      }
      if (relative || rules.pin.test(clause)) {
        const owners=new Map();
        for (const name of names) if (subjectKind(name)!=="step") {
          const ref=name.split(".")[0];
          owners.set(ref.toLowerCase(),ref);
        }
        if (!owners.size && !relative) continue;
        if (!relative && names.length===2 && owners.size===2) {
          const lead=rules.focus.exec(rest) || rules.identify.exec(rest);
          if (restatedPair(before,lead?rest.slice(subjectEnd(lead)):rest)) return text;
        }
        if (owners.size!==1 || rules.name.test(rest) || !rules.pin.test(rest))
          throw new Error("更正后的脚号缺少唯一位号，请写出完整焊盘号。");
        return owners.values().next().value+", "+rest;
      }
    }
    return text;
  }
  function subjectText(text) {
    const rules=subjectRules;
    text=subjectRepair(editMembers(text.normalize("NFKC").replace(/’/g,"'")).replace(new RegExp(data.subject.corrected,"gi")," "));
    text=omitSubject(unambiguousSubject(subjectScope(text)));
    const pronouns=subjectMatches("pronoun",text);
    if (pronouns.length===1) {
      const [p]=pronouns, prefix=text.slice(0,p.index), suffix=text.slice(p.index+p[0].length);
      const terms=subjectMatches("entity",prefix), first=rules.first.test(p[0]);
      if (terms.length===1) {
        const names=subjectMatches("name",prefix), slots=[...prefix.matchAll(new RegExp(data.pinGroups.slots,"gi"))];
        if (names.length===1 && slots.length===1 && subjectKind(names[0][0])==="owner") {
          const nums=[...slots[0][0].matchAll(new RegExp(data.pinGroups.digit,"gi"))].map(m=>numberOf(m[0]));
          const [a,b]=[names[0],slots[0]].sort((x,y)=>x.index-y.index);
          if (nums.length===2 && nums[0]!==nums[1] && a.index+a[0].length<=b.index &&
              rules.attach.test(prefix.slice(a.index+a[0].length,b.index))) {
            const key=names[0][0]+"."+nums[first?0:1];
            return prefix.slice(0,a.index)+prefix.slice(b.index+b[0].length)+key+suffix;
          }
        }
        throw new Error("前后指代缺少两个明确的位号、焊盘或步骤，请直接写出目标。");
      } else {
        if (terms.length!==2) throw new Error("前后指代缺少两个明确的位号、焊盘或步骤，请直接写出目标。");
        const [a,b]=terms;
        if (a[0].toLowerCase()===b[0].toLowerCase() || subjectKind(a[0])!==subjectKind(b[0]) ||
            !rules.join.test(prefix.slice(a.index+a[0].length,b.index)))
          throw new Error("前后指代的焊盘或步骤不能唯一确定，请直接写出目标。");
        return prefix.slice(0,a.index)+prefix.slice(b.index+b[0].length)+(first?a:b)[0]+suffix;
      }
    }
    return text;
  }
  const stepMatches=text=>[...text.matchAll(new RegExp(data.selector.guards.CODE,"gi"))];
  const stepKey=t=>t[0].toUpperCase()+t.slice(1).replace(/[ #]/g,"").padStart(3,"0");
  function listRank(label,count) {
    const rank=selection.editIndex.exec(label)?.[0];
    if (!rank) return 0;
    if (selection.editLast.test(rank)) return count;
    if (selection.editMiddle.test(rank)) return count%2?(count+1)/2:0;
    const n=rank==="首"?"1":numberOf(rank);
    return /^[0-9]{1,7}$/.test(n)?Number(n):0;
  }
  // Replace one verifiable slot of an explicit list, without assigning a
  // number to a relative row or changing the order of other operations.
  function amendSteps(words) {
    const held=new Set();
    const locate=(label,keys)=>selection.editTarget.test(label)?keys.indexOf(stepKey(label)):listRank(label,keys.length)-1;
    function conflicts(label,keys,at) {
      if (selection.heldEnds.test(label)) return at===0 || at===keys.length-1;
      if (selection.heldGroup.test(label)) {
        const raw=selection.heldCount.exec(label)[0], width=raw==="两"?"2":numberOf(raw);
        if (!/^[0-9]{1,7}$/.test(width) || !Number(width)) return true;
        if (selection.heldRest.test(label)) return Number(width)!==keys.length-1;
        const distance=selection.heldTail.test(label)?keys.length-1-at:at;
        return Number(width)>distance;
      }
      const names=stepMatches(label).map(m=>m[0]);
      return (names.length?names:[label]).some(t=>{const i=locate(t,keys);return i<0 || i>=keys.length || i===at;});
    }
    while (true) {
      const edits=["edit","editReverse","editInstead","editError","replaces"].flatMap(rule=>
        [...words.matchAll(new RegExp(data.checkSelection[rule],"gi"))].map(m=>({rule,m})));
      if (edits.length) {
        if (selection.heldAll.test(words))
          throw new Error("同时要求保留全部步骤和替换其中一项，请核对编号。");
        const keep=[...words.matchAll(new RegExp(data.checkSelection.held,"gi"))].find(
          m=>stepMatches(words.slice(0,m.index)).length);
        if (keep) {
          held.add(keep.slice(1).find(Boolean));
          words=subjectSplice(subjectBefore(words,keep),words.slice(subjectEnd(keep)));
          continue;
        }
      }
      let changed=false;
      for (const {rule,m} of edits.sort((a,b)=>a.m.index-b.m.index)) {
        let base=subjectBefore(words,m), tail=words.slice(subjectEnd(m));
        const labels=[], notice=selection.editNotice.exec(base), source=selection.editSource.exec(tail);
        if (notice) {
          labels.push(notice.slice(1).find(Boolean));
          base=subjectBefore(base,notice);
        }
        if (source) {
          labels.push(source[1]);
          tail=tail.slice(subjectEnd(source));
        }
        const members=stepMatches(base);
        const [old,replacement]=["editReverse","replaces"].includes(rule)?[m[2],m[1]]:m.slice(1).filter(Boolean);
        if (selection.editQuestion.test(tail) || (selection.editMore.test(tail) &&
            !edits.some(e=>e.m.index===words.length-tail.length)))
          throw new Error("一个步骤只能替换为一个确定的编号，请核对列表。");
        if (!members.length) {
          if (labels.length || held.size || !selection.editTarget.test(old))
            throw new Error("更正的步骤缺少原始列表，请给出完整步骤编号。");
          words=base+" "+replacement+tail;
          changed=true;
          break;
        }
        const keys=members.map(t=>stepKey(t[0]));
        const at=locate(old,keys);
        if (at<0 || at>=keys.length || new Set(keys).size!==keys.length ||
            selection.abbreviated.test(base) || labels.some(t=>locate(t,keys)!==at) ||
            [...held].some(t=>conflicts(t,keys,at)) ||
            keys.some((key,i)=>i!==at && key===stepKey(replacement)) ||
            members.slice(1).some((t,i)=>!selection.editJoin.test(base.slice(subjectEnd(members[i]),t.index))))
          throw new Error("步骤列表或替换位置不明确，请逐项写出更正后的完整编号。");
        const item=members[at];
        words=subjectSplice(base.slice(0,item.index)+replacement+base.slice(subjectEnd(item)),tail);
        changed=true;
        break;
      }
      if (!changed) {
        if (selection.badEdit.test(words) || selection.incompleteEdit.test(words))
          throw new Error("步骤替换尚不明确，请直接给出要核对的编号列表。");
        const refs=stepMatches(words);
        if (refs.length>2) {
          const [a,b,c]=refs.slice(-3);
          if (selection.editJoin.test(words.slice(subjectEnd(a),b.index)) && selection.selfEdit.test(words.slice(subjectEnd(b),c.index))) {
            if (refs.slice(0,-2).some(t=>stepKey(t[0])===stepKey(c[0])) || selection.editQuestion.test(words.slice(subjectEnd(c))))
              throw new Error("更正后的步骤重复或不明确，请核对计划。");
            return words.slice(0,b.index)+words.slice(c.index);
          }
        }
        return words;
      }
    }
  }
  const stepScope=s=>stepMatches(s).length || locationMatch("prefix",s) || selection.extraRows.test(s) ||
    selection.regular.test(s) || new RegExp(data.planQuery.rules.position,"i").test(s);
  function activeSteps(words) {
    const items=stepMatches(words);
    if (items.length && selection.withdrawn.test(words.slice(subjectEnd(items[items.length-1]))))
      throw new Error("最后一个步骤已撤回，请明确写出保留的编号。");
    const resets=[data.checkSelection.restart,data.selector.guards.RESTART].flatMap(
      pattern=>[...words.matchAll(new RegExp(pattern,"gi"))]);
    for (const marker of resets.sort((a,b)=>subjectEnd(b)-subjectEnd(a))) {
      const before=words.slice(0,marker.index), rest=words.slice(subjectEnd(marker));
      const after=rest.replace(/^[ .,;:。!?]+/,"");
      if (!stepScope(before) || !stepScope(after)) continue;
      if (!selection.editQuestion.test(rest)) return after;
    }
    for (let i=items.length-1;i>0;--i) {
      const old=items[i-1], fresh=items[i], before=words.slice(0,old.index);
      const gap=words.slice(subjectEnd(old),fresh.index), tail=words.slice(subjectEnd(fresh));
      const cancel=selection.withdrawn.exec(gap);
      if (cancel && new Set(items.slice(0,i).map(t=>stepKey(t[0]))).size===1) {
        if (stepKey(old[0])===stepKey(fresh[0]))
          throw new Error("撤回与保留的步骤相同，请明确需要的编号。");
        return (words.slice(subjectEnd(items[0]),old.index)+gap.slice(subjectEnd(cancel))+words.slice(fresh.index)).trim();
      }
      const repair=selection.revised.exec(gap) ||
        (selection.historic.test(words.slice(0,fresh.index)) && selection.contrast.exec(gap));
      const adjacent=selection.adjacent.test(gap) || (items.length>i+1 &&
        selection.editJoin.test(words.slice(subjectEnd(fresh),items[i+1].index)) && selection.newList.test(gap));
      if (!repair && !adjacent) continue;
      const join=i>1 && words.slice(subjectEnd(items[i-2]),old.index);
      if (selection.editQuestion.test(tail) || (i>1 && items.length===i+1 && selection.span.test(join)))
        throw new Error("更正的步骤或范围尚不确定，请写出完整列表。");
      if (adjacent && selection.draft.test(before)) return before+words.slice(fresh.index);
      if (i>1 && items.length===i+1) {
        throw new Error("请明确需要替换哪个步骤，或列出全部新编号。");
      }
      if (i===1 && items.length===2 && !(repair && gap.slice(0,repair.index).trim()))
        return before+words.slice(fresh.index);
      return words.slice(fresh.index);
    }
    return words;
  }
  function references(word,keepExclusions=false) {
    const normalized=word.normalize("NFKC").replace(/’/g,"'").replace(/ +/g," ");
    let text=stepScope(normalized)?activeSteps(subjectText(amendSteps(normalized))):subjectText(normalized);
    if (keepExclusions) text=text.replace(new RegExp(data.checkSelection.omitClause,"gi"),
      (match,index)=>selection.listed.test(text.slice(0,index))?", 排除 ":match);
    const keep = text.split(/[，。;；,?!？！]+|(?<!rev)(?<!vs)[.](?=\s)/i)
      .filter(c=>c.trim() && (!data.dismiss.some(p=>c.trim().toLowerCase().startsWith(p)) ||
        selection.keepRowExclusion.test(c.trim())) &&
        !new RegExp(data.selector.guards.DEFERRED).test(c.trim().toLowerCase()));
    if (keepExclusions) return keep.join(", ").trim();
    return spoken(keep.join(", ").trim().replace(new RegExp(data.omit,"gi")," ")
      .replace(new RegExp(data.connector,"gi"),"$1"));
  }
  function findKey(raw, pool) {
    if (pool.includes(raw)) return raw;
    const hits = pool.filter(p=>p.toLowerCase()===raw.toLowerCase());
    if (hits.length!==1) throw new Error("找不到唯一焊盘 "+raw+"，请核对位号和脚号。");
    return hits[0];
  }
  function* numericForms(words) {
    for (const [regex,reverse] of forms) for (const m of words.matchAll(regex)) {
      const groups=m.slice(1);
      const ref=reverse?groups.pop():groups.shift();
      const nums=groups.filter(Boolean).map(numberOf);
      if (nums.length!==new Set(nums).size) throw new Error("两端指向同一焊盘，请提供两个不同的脚号。");
      yield [m,nums.map(n=>ref+"."+n)];
    }
  }
  function expanded(words) {
    const edits=[];
    for (const [m,keys] of numericForms(words))
      if (keys.length===1) edits.push([m.index,m.index+m[0].length,keys[0]]);
    let out="",end=0;
    edits.sort((a,b)=>a[0]-b[0] || b[1]-a[1]);
    for (const [start,stop,key] of edits) if (start>=end) {
      out+=words.slice(end,start)+key;
      end=stop;
    }
    return out+words.slice(end);
  }
  function checkNotes(words,old,now) {
    const sides=old?(now?["prior","current"]:["prior"]):["current"];
    const text=expanded(words), group=[];
    for (const m of text.matchAll(new RegExp(data.pad,"gi"))) {
      const tail=text.slice(m.index+m[0].length);
      const last=group[group.length-1];
      if (last && !speech.padJoin.test(text.slice(last.index+last[0].length,m.index))) group.length=0;
      group.push(m);
      let lines=speech.lineNote.exec(tail), link=speech.linkedNet.exec(tail);
      if(link && link[1]!==link[1].toUpperCase() && speech.timeLink.test(link[0])) link=null;
      if (link) lines=speech.lineNote.exec(tail.slice(link[0].length).replace(/^[, ]+/,""));
      else if (lines) link=speech.linkedNet.exec(tail.slice(lines[0].length).replace(/^[, ]+/,""));
      if (lines) {
        const numbers=lines[0].match(/[0-9]+/g), pins=numbers.length>1?group:[m];
        if (numbers.length!==pins.length) throw new Error("映射行号与焊盘数量不符，请逐个标注。");
        for (const [i,pin] of pins.entries()) for (const side of sides) {
          const key=findKey(pin[1],Object.keys(board.facts).filter(k=>board.facts[k][side]));
          if (String(board.facts[key][side].line)!==numbers[i].replace(/^0+/,""))
            throw new Error(key+" 的映射行号与图纸不符，请核对版本和脚号。");
        }
      }
      const note=speech.keyNote.exec(tail);
      if (note && m[1].toLowerCase()!==note[1].toLowerCase()) throw new Error("括注的焊盘与指定焊盘不符。");
      const net=speech.netNote.exec(tail);
      if (link || (net && (net[1] || ((net[2].includes("_") || (/[A-Z]/.test(net[2]) && net[2]===net[2].toUpperCase())) &&
                            !isStep.test(net[2].toLowerCase()))))) {
        const claim=link?link[1]:net[2];
        for (const side of sides) {
          const key=findKey(m[1],Object.keys(board.facts).filter(k=>board.facts[k][side]));
          if ((board.facts[key][side].net||"").toLowerCase()!==claim.toLowerCase())
            throw new Error(key+" 的网名注记与图纸不符，请核对版本和脚号。");
        }
      }
    }
  }
  function peerOwner(words) {
    const m=speech.sameNet.test(words) && speech.peer.exec(words);
    return m?(m[1]||m[2]).toLowerCase():null;
  }
  // Keep revision order. "Same contact" follows the source pin only, whereas
  // "pin numbers in each revision" needs lookups in both real pad tables.
  const groupRules=data.signalGroups;
  function contactVersions(text) {
    text=text.normalize("NFKC");
    const labels=new Map(),id=new RegExp("^"+groupRules.drawingId+"$","i");
    for (const [side,name] of [["旧版",board.old],["新版",board.current]]) if (name && id.test(name)) {
      for (const tag of [name.toLowerCase(),name.toLowerCase().split("-").pop()]) {
        if (!labels.has(tag)) labels.set(tag,new Set());
        labels.get(tag).add(side);
      }
    }
    if (!labels.size || !new RegExp(groupRules.tagged,"i").test(text)) return text;
    const owners=new Set(Object.keys(board.facts).map(k=>k.split(".")[0].toLowerCase()));
    for (const fact of Object.values(board.facts)) for (const side of ["current","prior"])
      if (fact[side]?.net) owners.add(fact[side].net.toLowerCase());
    for (const [i,pattern] of groupRules.qualified.entries()) {
      const claim=new RegExp("(?:"+pattern+") *("+groupRules.drawingId+")","gi");
      for (const m of text.matchAll(claim)) {
        const tag=m[1].toLowerCase();
        if (labels.has(tag) && !owners.has(tag) && !labels.get(tag).has(i?"新版":"旧版"))
          throw new Error("指定版本与所给图纸不符，请核对基准版和当前版。");
      }
    }
    return text.replace(new RegExp(groupRules.tagged,"gi"),(all,...groups)=>{
      const tags=groups.slice(0,4).filter(Boolean).map(tag=>tag.toLowerCase());
      if (!tags.some(tag=>labels.has(tag)) || tags.some(tag=>owners.has(tag))) return all;
      for (const tag of tags) {
        const sides=labels.get(tag);
        if (sides?.size!==1) throw new Error("指定版本不能唯一标识所给图纸，请核对基准版和当前版。");
        all=all.replace(new RegExp("(?<![a-z0-9_-])"+tag+"(?![a-z0-9_-])","gi"),[...sides][0]);
      }
      return all;
    });
  }
  function revisionMarkers(words,tokens) {
    const labels=new Map(),marks=[];
    for (const [prior,name] of [[true,board.old],[false,board.current]]) if (name) {
      for (const text of [name,name.split("-").pop()]) {
        const tag=text.toLowerCase();
        if (!labels.has(tag)) labels.set(tag,new Set());
        labels.get(tag).add(prior);
      }
    }
    function addTag(i,j,value,expected) {
      const sides=labels.get(value.toLowerCase());
      if (!sides || (expected!==undefined && !sides.has(expected)))
        throw new Error("指定版本与所给图纸不符，请核对基准版和当前版。");
      if (sides.size!==1) throw new Error("版本简称不能唯一标识图纸，请指定完整版本名。");
      marks.push([i,j,[...sides][0]]);
    }
    for (const [old,pattern] of [[true,data.priorWords],[false,data.currentWords]])
      for (const m of words.matchAll(new RegExp(pattern,"gi"))) marks.push([m.index,m.index+m[0].length,old]);
    for (const m of words.matchAll(new RegExp(data.revision,"gi"))) {
      if (!new RegExp("^"+data.revArticle,"i").test(words.slice(m.index)))
        addTag(m.index,m.index+m[0].length,m.slice(1).join(""));
    }
    for (const m of words.matchAll(new RegExp(groupRules.pair,"gi"))) {
      const first=m[1]||m[3],second=m[2]||m[4];
      if (!isUpperName(second) && !labels.has(second.toLowerCase())) continue;
      const j=m.index+m[0].length, i=m.index+m[0].indexOf(" ")+1;
      const k=words.indexOf(first,i);
      addTag(k,k+first.length,first);
      addTag(j-second.length,j,second);
    }
    for (const m of words.matchAll(new RegExp(groupRules.short,"gi"))) {
      const letter=m[1]||m[2], j=m.index+m[0].length;
      if (isUpperName(letter)) addTag(j-letter.length,j,letter);
    }
    for (const m of words.matchAll(new RegExp(groupRules.drawings,"gi"))) {
      const tags=m.slice(1).filter(Boolean);
      if (tags.every(isUpperName)) {
        const i=m.index+m[0].lastIndexOf(tags[0],m[0].length-2), j=m.index+m[0].length;
        addTag(i,i+tags[0].length,tags[0]);
        addTag(j-tags[1].length,j,tags[1]);
      }
    }
    for (const [index,prefix] of groupRules.qualified.entries()) {
      const pattern=new RegExp("(?:"+prefix+") *([A-Z])(?![a-zA-Z0-9_-])","g");
      for (const m of words.matchAll(pattern)) {
        const j=m.index+m[0].length;
        addTag(j-1,j,m[1],index===0);
      }
    }
    for (const t of tokens) {
      if (t.lower.includes("-") && (labels.has(t.lower) ||
          (/\b(?:on|in|from|to) +$/i.test(words.slice(0,t.start)) && [...labels.keys()].some(label=>
            label.includes("-") && t.lower.slice(0,t.lower.lastIndexOf("-"))===label.slice(0,label.lastIndexOf("-"))))))
        addTag(t.start,t.end,t.raw);
    }
    return marks.sort((a,b)=>a[0]-b[0] || a[1]-b[1] || Number(a[2])-Number(b[2]));
  }
  function isUpperName(s) {
    return /[A-Z]/.test(s) && s===s.toUpperCase();
  }
  function comparisonSides(words,sides,retain=false,middle=false) {
    const g=groupRules;
    if (sides.length<2) {
      if (retain || new RegExp(g.both,"i").test(words)) return [true,false];
      if (new RegExp(g.motion,"i").test(words) && (middle || new RegExp(g.assignment,"i").test(words))) {
        if (sides.length) throw new Error(g.mixed);
        return [true,false];
      }
    }
    return sides;
  }
  // A pair of literal net names is evidence of a label family. It says
  // nothing about electrical direction, wiring or which tip to use.
  function familyKeys(side,ref,stem) {
    const g=groupRules, fail=()=>{throw new Error(g.pairError)};
    stem=stem.toLowerCase();
    if (Object.prototype.hasOwnProperty.call(g.familyAlias,stem)) stem=g.familyAlias[stem];
    const table=Object.entries(board.facts).filter(([,p])=>p[side]).map(([k,p])=>[k,p[side].net||""]);
    const entries=table.filter(([k])=>k.split(".")[0].toLowerCase()===ref.toLowerCase());
    if (new Set(entries.map(([k])=>k.split(".")[0])).size!==1) fail();
    let keys;
    if (stem==="ground") {
      if ((side==="prior" && board.partial) || table.some(([,n])=>n!=="GND" &&
          (/gnd|ground|地/i.test(n) || n.normalize("NFKC").toLowerCase()==="gnd"))) fail();
      keys=entries.filter(([,n])=>n==="GND").map(([k])=>k);
    } else {
      const serial=stem==="serial";
      if (serial) {
        const prefix=new RegExp(g.serialStem,"i");
        const prefixes=new Set(entries.map(([,n])=>prefix.exec(n)?.[1].toLowerCase()).filter(Boolean));
        if (prefixes.size!==1) fail();
        [stem]=prefixes;
      }
      const members=entries.filter(([,n])=>n.toLowerCase().startsWith(stem) &&
          (n.length===stem.length || "_./+-".includes(n[stem.length])));
      if (serial && entries.some(([k,n])=>new RegExp(g.serialLabel,"i").test(n)!==members.some(([j])=>j===k)))
        fail();
      const parsed=members.map(([,n])=>new RegExp(g.member,"i").exec(n.slice(stem.length).toLowerCase()));
      if (parsed.length!==2 || parsed.some(m=>!m) || parsed[0][1]!==parsed[1][1] ||
          !g.complements.some(pair=>pair.every(t=>parsed.some(m=>(m[2]||m[3])===t)))) fail();
      keys=members.map(([k])=>k);
    }
    if (keys.length!==2) fail();
    if (keys.every(k=>/^[1-9][0-9]{0,14}$/.test(k.split(".")[1])))
      return keys.sort((a,b)=>Number(a.split(".")[1])-Number(b.split(".")[1]));
    return keys.sort();
  }
  function familyGroup(words,group,tokens,owners,marks) {
    const g=groupRules, stem=group.slice(1).find(Boolean), ref=new RegExp("^"+g.ref+"$","i");
    const outside=t=>t.start<group.index || t.start>=group.index+group[0].length;
    const targets=tokens.filter(t=>ref.test(t.raw) && outside(t));
    if (targets.length!==1) return null;
    const [owner]=targets;
    if (!owners.has(owner.lower) ||
        new RegExp(g.alternative,"i").test(words.replace(new RegExp(g.outcomes,"gi")," ")) ||
        words.match(new RegExp(g.family,"gi")).length!==1 || /[@#]/.test(words) ||
        tokens.some(t=>t!==owner && outside(t) && ((isUpperName(t.raw) && t.raw!=="I") || t.raw.includes("_"))))
      throw new Error(g.unbound);
    const sides=comparisonSides(words,[...new Set(marks.map(m=>m[2]))]);
    const selected=[],names=[];
    for (const old of sides.length?sides:[false]) {
      const side=old?"prior":"current",keys=familyKeys(side,owner.raw,stem);
      names.push(keys.map(k=>board.facts[k][side].net).sort());
      selected.push(keys);
    }
    if (selected.length===2 && (names[0].some((n,i)=>names[1][i]!==n) ||
        (selected[0].some((k,i)=>selected[1][i]!==k) && (new RegExp(g.trace,"i").test(words) ||
        !(new RegExp(g.perRevision,"i").test(words) ||
          (new RegExp(g.assignment,"i").test(words) && new RegExp(g.motion,"i").test(words)))))))
      throw new Error(g.mixed);
    const pos=Math.min(owner.start,group.index);
    return [...new Set(selected.flat())].map(k=>[pos,k]);
  }
  function middleKey(side,ref,count) {
    const entries=Object.entries(board.positions).filter(([k,row])=>
      row[side] && k.split(".")[0].toLowerCase()===ref.toLowerCase());
    const owners=new Set(entries.map(([k])=>k.split(".")[0])),n=entries.length;
    const fail=()=>{throw new Error("无法同时确认编号和空间的中间焊盘，请指定完整脚号。")};
    if (owners.size!==1 || n<3 || n%2===0 || (count && count!==String(n))) fail();
    const [owner]=owners, keys=Array.from({length:n},(_,i)=>owner+"."+(i+1));
    const row=keys.map(k=>board.positions[k]?.[side]);
    if (row.some(p=>!p) || new Set(row.map(p=>p.face)).size!==1) fail();
    for (const axis of ["x","y"]) {
      const coords=row.map(p=>p[axis]),pitch=(coords[n-1]-coords[0])/(n-1);
      if (coords.some((v,i)=>!Number.isFinite(v) || Math.abs(v)>=1e8 || Math.abs(v-(coords[0]+i*pitch))>1e-5)) fail();
    }
    if (["x","y"].every(a=>Math.abs(row[0][a]-row[n-1][a])<=2e-5*(n-1))) fail();
    return keys[(n-1)/2];
  }
  function middleGroup(words,middle,tokens,marks,names) {
    const g=groupRules,ref=new RegExp("^"+g.ref+"$","i"),refs=tokens.filter(t=>ref.test(t.raw));
    const widths=[...words.matchAll(new RegExp(data.pinGroups.width,"gi"))];
    if (refs.length!==1 || widths.length>1 || words.match(new RegExp(data.pinGroups.middle,"gi")).length!==1 ||
        new RegExp(g.alternative,"i").test(words) || /[@#]/.test(words) ||
        tokens.some(t=>!refs.includes(t) && (names.has(t.lower) || t.raw.includes("_") ||
          (/[0-9]/.test(t.raw) && !widths.some(m=>m.index<=t.start && t.start<m.index+m[0].length)))))
      throw new Error(g.unbound);
    const count=widths.length?numberOf(widths[0][1]||widths[0][2]):null;
    const sides=comparisonSides(words,[...new Set(marks.map(m=>m[2]))],false,true);
    const keys=new Set((sides.length?sides:[false]).map(old=>middleKey(old?"prior":"current",refs[0].raw,count)));
    if (keys.size!==1) throw new Error(g.mixed);
    return [[middle.index,[...keys][0]]];
  }
  function signalGroup(words,resolve) {
    const g=groupRules;
    const family=new RegExp(g.family,"i").exec(words),middle=pinRules.middle.exec(words);
    if (!middle && !family && !new RegExp(g.locate,"i").test(words)) return null;
    let tokens=[...words.matchAll(new RegExp(g.contactToken,"gi"))].map(m=>({
      raw:m[0],lower:m[0].toLowerCase(),start:m.index,end:m.index+m[0].length
    }));
    const ref=new RegExp("^"+g.ref+"$","i");
    if (!tokens.some(t=>ref.test(t.raw))) return null;
    const owners=new Set(Object.keys(board.facts).map(k=>k.split(".")[0].toLowerCase()));
    if ((words.match(new RegExp(data.selector.guards.CODE,"gi"))||[]).some(t=>!owners.has(t.toLowerCase()))) return null;
    const names=new Set(Object.values(board.facts).flatMap(p=>[p.current?.net,p.prior?.net])
      .filter(Boolean).map(n=>n.toLowerCase()));
    if (names.has("gnd")) for (const name of ["ground","地网","地线","接地"]) names.add(name);
    if (tokens.some(t=>(isUpperName(t.raw) || t.raw.includes("_")) && !names.has(t.lower) && !owners.has(t.lower) &&
        new RegExp(g.historical,"i").test(words.slice(0,t.start)) &&
        new RegExp(g.physical,"i").test(words.slice(t.end)))) throw new Error(g.unbound);
    if (!middle && !family && !tokens.some(t=>names.has(t.lower))) return null;
    const marks=revisionMarkers(words,tokens);
    tokens=tokens.filter(t=>!marks.some(([i,j])=>i<=t.start && t.start<j));
    if (middle) {
      if (family) throw new Error(g.unbound);
      return middleGroup(words,middle,tokens,marks,names);
    }
    if (family) return familyGroup(words,family,tokens,owners,marks);
    const list=new RegExp("^"+g.list+"$","i");
    const grouped=items=>items.every((item,i)=>!i || list.test(words.slice(items[i-1].end,item.start)));
    const prefix=new RegExp(g.prefix,"i"),suffix=new RegExp(g.suffix,"i");
    const candidates=tokens.filter(t=>names.has(t.lower));
    let nets=candidates.filter(t=>isUpperName(t.raw) || !/^[a-z]+$/i.test(t.raw) ||
      prefix.test(words.slice(0,t.start)) || suffix.test(words.slice(t.end)));
    if (!nets.length) return null;
    if (grouped(candidates)) nets=candidates;
    const refs=tokens.filter(t=>ref.test(t.raw) && (owners.has(t.lower) || !nets.includes(t)));
    const last=nets[nets.length-1];
    if (new RegExp(g.alternative,"i").test(words) || refs.some(t=>!owners.has(t.lower)))
      throw new Error(g.unbound);
    if (!refs.length || !grouped(refs) || !grouped(nets)) return null;
    if (refs.length>1 && !new RegExp(g.shared,"i").test(words)) return null;
    if (nets.some(t=>refs.includes(t))) throw new Error("网名和位号重名，请用完整焊盘号。");
    if (refs.length>1 && nets.length>1) throw new Error(g.unbound);
    if (new Set(nets.map(t=>t.lower)).size<nets.length) throw new Error("网名重复，请明确指定不同的焊盘。");
    let sides=[...new Set(marks.map(m=>m[2]))];
    const retain=new RegExp(g.retain,"i").test(words);
    let trace=new RegExp(g.trace,"i").exec(words),source=null;
    if (nets.length===1 && !retain && new RegExp(g.physical,"i").test(words.slice(last.end))) {
      source=new RegExp(g.historical,"i").exec(words.slice(0,last.start));
      if (source) {
        const before=new Set(marks.filter(([,end])=>end<=source.index).map(([,end,old])=>old));
        if (before.size===1 && before.has(false)) throw new Error(g.mixed);
        sides=[true]; trace=null;
      }
    }
    if (trace && !retain && sides.length===1 && trace.index<marks[0][0]) throw new Error(g.mixed);
    if (!source && (!trace || retain || new RegExp(g.both,"i").test(words))) sides=comparisonSides(words,sides,retain);
    if (sides.length>1) {
      if (trace && !retain) {
        const change=marks.find(m=>m[2]!==sides[0])?.[0]??-1;
        if (change<last.end || marks.some(([i,j,old])=>old===sides[0] && (i>change || list.test(words.slice(j,change)))))
          throw new Error(g.mixed);
        sides=sides.slice(0,1);
      } else if (!(retain || new RegExp(g.perRevision,"i").test(words) ||
                   (new RegExp(g.assignment,"i").test(words) && new RegExp(g.motion,"i").test(words))))
        throw new Error(g.mixed);
    }
    for (const token of tokens) {
      if (refs.includes(token) || nets.includes(token)) continue;
      for (const t of nets) {
        const gap=words.slice(Math.min(t.end,token.end),Math.max(t.start,token.start));
        if (!list.test(gap)) continue;
        if (isUpperName(token.raw) || token.raw.includes("_") ||
            (["、","和","与","及","跟","and","&","/"].includes(gap.trim()) &&
             !["where","which","what","how","then","is","are","do","does"].includes(token.lower)))
          throw new Error(g.unbound);
      }
    }
    const keys=new Set(),pos=Math.min(nets[0].start,refs[0].start);
    for (const old of sides.length?sides:[false]) {
      const found=refs.flatMap(r=>nets.map(n=>resolve(r.raw,n.raw,false,old,!old)));
      if (new Set(found).size!==found.length)
        throw new Error("同一版的多个名称指向同一焊盘，请明确指定不同的脚号。");
      for (const key of found) keys.add(key);
    }
    return [...keys].map(key=>[pos,key]);
  }

  // Scope a drawing comparison before filtering by the actual net labels.
  // null means the complete report. [] is a verified empty selection.
  const changeRules=Object.fromEntries(Object.entries(groupRules.change).map(([k,p])=>[k,new RegExp(p,"i")]));
  const changeMatches=(key,text)=>[...text.matchAll(new RegExp(groupRules.change[key],"gi"))];
  function unboundChange() { throw new Error("不能确定换版对照范围，请明确给出位号、脚号或定位网名的版本。"); }
  function unknownChange() { throw new Error("找不到所指的位号或网名，请核对两版图纸。"); }
  function invalidSpan() { throw new Error("指定脚号范围与焊盘列表不符，请核对每个端点和中间脚号。"); }
  function invalidLimits() { throw new Error("不能确定限定的焊盘范围，请明确列出要保留的位号和脚号。"); }
  function changeFilter(words,omit) {
    const has=key=>changeRules[key].test(words);
    const changed=omit || has("onlyDiff"),same=has("onlySame");
    const keep=changeRules.keep.test(words.replace(new RegExp(groupRules.change.omitSame,"gi")," "));
    if (changed && (same || keep)) unboundChange();
    if (keep) return "all";
    if (same || (!changed && has("select") && has("same"))) return "same";
    if (has("swap") && has("select") && !has("layout")) return "swap";
    if (has("purpose") && !has("net") && !changed) return null;
    if (changed || has("changedPins") || has("restrictive") || (has("compare") && has("net")) || (has("select") &&
        changeRules.diff.test(words.replace(new RegExp(groupRules.change.notice,"gi")," "))))
      return has("layout") && !has("net")?"issues":"changed";
    if (has("select") && has("layout") && !has("net")) return "issues";
    return null;
  }
  function changeSpan(words,refs,pool,contacts=false) {
    const spans=changeMatches("span",words);
    if (!spans.length) {
      if (changeRules.interval.test(words)) invalidSpan();
      return null;
    }
    const m=spans[0],g=changeRules;
    if (["到","至","to"].includes((m[3]||m[7]).toLowerCase()) &&
        (m[6] || m[1] && !/s$/i.test(m[1])) && !g.rangeCue.test(words) && (contacts || !g.select.test(words)))
      return null;
    const tail=words.slice(m.index+m[0].length), rest=words.slice(0,m.index)+" "+tail;
    if (!refs.length || spans.length>1 || new RegExp(data.pad).test(words) || pinSlots(rest).length ||
        /[()@]/.test(words) || ["alternative","otherNumber","invalidNext","range"].some(k=>pinRules[k].test(tail)) ||
        (refs.length>1 && !g.distributed.test(words))) contacts?invalidLimits():unboundChange();
    const nums=[m[2]||m[5],m[4]||m[8]].map(numberOf);
    if (nums.some(n=>!/^[1-9][0-9]{0,14}$/.test(n))) invalidSpan();
    const [a,b]=nums.map(Number), step=b>a?1:-1;
    if (a===b || Math.abs(a-b)>=pool.length) invalidSpan();
    const keys=[];
    for (const ref of refs) for (let n=a;n!==b+step;n+=step) keys.push(findKey(ref+"."+n,pool));
    return keys;
  }
  function changeOrder(a,b) {
    const [x,y]=[a,b].map(k=>k.split(".").pop());
    const [u,v]=[x,y].map(n=>/^[0-9]{1,15}$/.test(n));
    if (u && v && Number(x)!==Number(y)) return Number(x)-Number(y);
    return u!==v?(u?-1:1):x<y?-1:x>y?1:0;
  }
  function changePhases(refs,pool) {
    return refs.flatMap(ref=>{
      const pairs=["current","prior"].map(side=>{
        const hits=pool.filter(k=>k.split(".")[0]===ref && changeRules.phaseNet.test(board.facts[k][side]?.net||""));
        const names=hits.map(k=>board.facts[k][side].net).sort();
        const parts=names.map(n=>changeRules.phaseNet.exec(n.toLowerCase()));
        if (hits.length!==2 || parts[0][1]!==parts[1][1] || parts[0][2]!==parts[1][2] || parts[0][3]===parts[1][3])
          unboundChange();
        return [hits.sort(changeOrder),names];
      });
      if (JSON.stringify(pairs[0])!==JSON.stringify(pairs[1])) unboundChange();
      return pairs[0][0];
    });
  }
  function changeSource(words,nets,marks) {
    if (!nets.length) return null;
    const g=changeRules,head=nets[0],prefix=words.slice(0,head.start),tail=words.slice(head.end);
    const qualifiers=marks.filter(([i])=>i>=head.end && g.afterNet.test(words.slice(head.end,i)));
    const end=Math.max(head.end,...qualifiers.map(m=>m[1]));
    if (nets.slice(1).some(t=>t.lower!==head.lower || !g.aside.test(words.slice(end,t.start)) ||
        !g.moved.test(words.slice(t.end)))) return null;
    const rule=(key,text)=>new RegExp(groupRules[key],"i").test(text);
    if (!(g.anchor.test(words) || rule("trace",words) || rule("physical",tail) ||
          g.historical.test(prefix) || g.present.test(prefix))) return null;
    if (rule("retain",words) || rule("perRevision",words) && !g.anchor.test(words)) return null;
    if (rule("alternative",words) || qualifiers.some(([,j,side])=>marks.some(([i,,other])=>
        i>=j && side!==other && g.sourcePair.test(words.slice(j,i))))) throw new Error(groupRules.mixed);
    const after=new Set(qualifiers.map(m=>m[2]));
    if (after.size>1) throw new Error(groupRules.mixed);
    if (after.size) {
      const [old]=after;
      if (old && g.present.test(prefix) || !old && rule("historical",prefix)) throw new Error(groupRules.mixed);
      return old;
    }
    if (g.present.test(prefix)) return false;
    if ((g.historical.test(prefix) || rule("historical",prefix)) && !/\bhad +$/i.test(prefix)) return true;
    const before=new Set(marks.filter(m=>m[1]<=head.start).map(m=>m[2]));
    return before.size===1 && g.anchor.test(words)?[...before][0]:null;
  }
  function contactExclusions(text) {
    const excluded=changeMatches("omitPad",text);
    if (excluded.length) {
      const [m]=excluded,tail=text.slice(m.index+m[0].length);
      if (excluded.length>1 || changeRules.moreOmitted.test(tail)) invalidLimits();
      text=text.slice(0,m.index)+" "+tail;
    }
    return [text,excluded];
  }
  const contactParity=words=>new Set(changeMatches("parity",words).map(m=>
    ["偶","双","even"].includes((m[1]||m[2]||m[3]).toLowerCase())));
  const contactUnits=text=>text.replace(new RegExp(groupRules.change.parity,"gi"),
    (all,odd,single,en)=>en?" pins ":" 脚号 ");
  const omitNumbers=text=>text.replace(new RegExp(groupRules.change.omitNumber,"gi"),"$1pin ");
  function coverageLimits(question) {
    const g=changeRules;
    if (!(g.parity.test(question) || g.omitPad.test(question) || g.omitNumber.test(question)) ||
        new RegExp(data.selector.guards.CODE,"i").test(question)) return [question,null];
    const words=normalizeContactList(question,false);
    if (!g.span.test(words)) return [question,null];
    const [text,excluded]=contactExclusions(omitNumbers(question));
    return [contactUnits(text),[words,excluded,contactParity(words)]];
  }
  function restrictContacts(keys,pool,words,excluded,parity,direct=true) {
    if (excluded.length) {
      const [m]=excluded;
      let drop=m[1];
      if (!drop) {
        const bound=new Set(keys.map(k=>k.split(".")[0]));
        if (bound.size!==1) invalidLimits();
        drop=[...bound][0]+"."+numberOf(m[2]||m[3]);
      }
      drop=findKey(drop,pool);
      if (!keys.includes(drop)) invalidLimits();
      keys=keys.filter(k=>k!==drop);
    }
    if (parity.size) {
      if (parity.size>1 || keys.some(k=>!/^[1-9][0-9]{0,14}$/.test(k.split(".").pop()))) invalidSpan();
      const kept=keys.filter(k=>parity.has(Number(k.split(".").pop())%2===0));
      for (const m of changeMatches("parity",words)) {
        const count=pinRules.orderCount.exec(words.slice(0,m.index));
        if (count && numberOf(count[1])!==String(kept.length)) invalidLimits();
        if (!direct && kept.length!==keys.length && changeRules.numberedParity.test(words.slice(m.index+m[0].length)))
          invalidLimits();
      }
      keys=kept;
    }
    return keys;
  }
  function changePads(question) {
    const g=changeRules;
    const pool=Object.keys(board.facts),pad=new RegExp(data.pad);
    question=contactFocus(contactVersions(question),pool).replace(new RegExp(groupRules.change.tags,"gi"),"$1 ");
    let focused=subjectText(question);
    if (g.omitNumber.test(focused) && g.span.test(normalizeContactList(focused,false))) focused=omitNumbers(focused);
    const omit=g.omitSame.test(focused),[positive,excluded]=contactExclusions(focused);
    if (excluded.length) question=positive;
    const words=normalizeContactList(references(question),true,true);
    let mode=changeFilter(words,omit);
    const drawingWords=g.coordinates.test(words)?
      words.replace(new RegExp(groupRules.change.axes,"gi"),m=>" ".repeat(m.length)):words;
    const raw=[...drawingWords.matchAll(new RegExp(groupRules.contactToken,"gi"))].map(m=>({
      raw:m[0],lower:m[0].toLowerCase(),start:m.index,end:m.index+m[0].length
    }));
    const marks=revisionMarkers(drawingWords,raw), tagged=i=>marks.some(([a,b])=>a<=i && i<b);
    const owners=new Map(),byRef=new Map(),names=new Set();
    for (const k of pool) {
      const ref=k.split(".")[0],lower=ref.toLowerCase();
      if (!owners.has(lower)) owners.set(lower,new Set());
      owners.get(lower).add(ref);
      if (!byRef.has(ref)) byRef.set(ref,[]);
      byRef.get(ref).push(k);
      for (const side of ["current","prior"]) if (board.facts[k][side]?.net)
        names.add(board.facts[k][side].net.toLowerCase());
    }
    const tokens=raw.filter(t=>!tagged(t.start));
    const bare=[...words.matchAll(new RegExp(data.spoken.ref,"gi"))].filter(m=>
      !tagged(m.index) && (owners.has(m[0].toLowerCase()) || !names.has(m[0].toLowerCase())));
    let refs=[];
    for (const m of bare) {
      const key=m[0].toLowerCase(), matches=owners.get(key);
      if (matches?.size!==1) unknownChange();
      if (names.has(key)) unboundChange();
      const [ref]=matches;
      if (!refs.includes(ref)) refs.push(ref);
    }
    const parity=contactParity(words);
    const prefix=new RegExp(groupRules.prefix,"i"),suffix=new RegExp(groupRules.suffix,"i");
    const nets=tokens.filter(t=>names.has(t.lower) && (isUpperName(t.raw) || t.raw.includes("_") ||
      prefix.test(words.slice(0,t.start)) || suffix.test(words.slice(t.end))));
    if (parity.size>1 || speech.orElse.test(words) || g.orNumber.test(words) || g.badSpan.test(words)) unboundChange();
    const phase=g.phase.exec(words), sides=new Set(marks.map(m=>m[2]));
    const separate=g.newSubject.test(words) && nets.length===1 && sides.size===2;
    const source=refs.length && !pad.test(words) && !separate?changeSource(words,nets,marks):null;
    let keys=changeSpan(words,refs,pool), direct=keys!==null;
    if (nets.length && source===null && g.unclear.test(words) && !separate &&
        !new RegExp(groupRules.perRevision,"i").test(words) && !pad.test(words)) throw new Error(groupRules.mixed);
    if (direct && (phase || nets.length)) unboundChange();
    if (phase || source!==null || separate) {
      const list=new RegExp("^"+groupRules.list+"$","i");
      if (!refs.length || pad.test(words) || pinSlots(words).length || words.includes("(") ||
          (refs.length>1 && bare.some((m,i)=>i && !list.test(words.slice(bare[i-1].index+bare[i-1][0].length,m.index)))) ||
          (phase && (nets.length || changeMatches("phase",words).length>1))) unboundChange();
      direct=true;
      if (phase) keys=changePhases(refs,pool);
      else {
        const extra=g.unknownTail.exec(words.slice(nets[0].end));
        if (extra && !owners.has(extra[1].toLowerCase())) unboundChange();
        keys=[];
        for (const side of separate?sides:[source]) for (const ref of refs) {
          const hits=byRef.get(ref).filter(k=>
            (board.facts[k][side?"prior":"current"]?.net||"").toLowerCase()===nets[0].lower);
          if (hits.length!==1) unboundChange();
          if (!keys.includes(hits[0])) keys.push(hits[0]);
        }
      }
    }
    if (!direct) {
      let target=parity.size?contactUnits(question):question;
      if (mode && !nets.length) target=target.replace(new RegExp(groupRules.change.adjective,"gi"),"");
      keys=namedPads(target,true,true);
      if (keys.length) {
        const selected=new Set(keys.map(k=>k.split(".")[0].toLowerCase()));
        for (const m of bare) if (!selected.has(m[0].toLowerCase())) {
          const clause=words.slice(0,m.index).split(",").pop()+words.slice(m.index).split(",")[0];
          if (!g.report.test(clause)) unboundChange();
        }
      }
    }
    if (excluded.length && !refs.length && !keys.length) unboundChange();
    if (!keys.length && !refs.length && !mode && !parity.size) {
      if (pinSlots(words).length) unboundChange();
      return null;
    }
    if (direct || !keys.length) {
      const versions=new Set([board.old,board.current].filter(Boolean)
        .flatMap(n=>[n,n.split("-").pop()]).map(s=>s.toLowerCase()));
      for (const t of tokens) {
        if (owners.has(t.lower) || nets.includes(t) || t.raw==="I" || g.drawing.test(words.slice(t.start)) ||
            versions.has(t.lower) && g.labelSubject.test(words.slice(t.start)) ||
            phase && phase.index<=t.start && t.start<phase.index+phase[0].length) continue;
        if (isUpperName(t.raw) || t.raw.includes("_")) unknownChange();
      }
      if (!keys.length) {
        if (nets.length || pinSlots(words).length || parity.size && !refs.length || g.role.test(words)) unboundChange();
        if (!refs.length && [null,"all","issues"].includes(mode)) return null;
        if (!refs.length)
          refs=[...new Set(pool.filter(k=>board.facts[k].compared).map(k=>k.split(".")[0]))].sort();
        keys=refs.flatMap(ref=>byRef.get(ref).sort(changeOrder));
        if (!mode && !(parity.size || g.all.test(words) || g.net.test(words))) mode="issues";
      }
    }
    if (board.partial && keys.some(k=>!board.facts[k].compared))
      throw new Error("所查位号超出基准锁定范围，不能比较网名。");
    keys=restrictContacts(keys,pool,words,excluded,parity,direct);
    if (["changed","same"].includes(mode) && !excluded.length && !parity.size && keys.length===1 &&
        (source!==null || pad.test(words)) && !omit && !g.onlyDiff.test(words) && !g.onlySame.test(words))
      return keys;
    if (["changed","same"].includes(mode)) keys=keys.filter(k=>{
      const {current,prior}=board.facts[k];
      return current && prior && (current.net!==prior.net)===(mode==="changed");
    });
    if (mode==="issues") keys=keys.filter(k=>board.facts[k].changes.length);
    if (mode==="swap") keys=keys.filter(k=>board.facts[k].changes.includes("swap"));
    return keys;
  }
  class DirectionRequest extends Error {}
  function pairedLabels(question) {
    const words=references(question), group=[...words.matchAll(new RegExp(groupRules.direction,"gi"))];
    if (!board.old || group.length!==1 || new RegExp(data.selector.guards.CODE,"i").test(words)
        || new RegExp(data.pad).test(words)) return [];
    const refs=new Set((words.toLowerCase().match(new RegExp(data.spoken.ref,"g"))||[]));
    if (refs.size!==1) return [];
    const tokens=[...words.matchAll(new RegExp(groupRules.token,"gi"))].map(m=>({
      raw:m[0],lower:m[0].toLowerCase(),start:m.index,end:m.index+m[0].length
    }));
    const marks=revisionMarkers(words,tokens);
    if (!marks.length) return [];
    const old=marks[0][2];
    if (marks.some(m=>m[2]!==old) &&
        (marks[0][0]>=group[0].index || !new RegExp(groupRules.trace,"i").test(words) ||
         marks.some(m=>m[2]!==old && m[0]<group[0].index+group[0][0].length))) return [];
    const matches=[], expr=new RegExp(data.directionCandidate,"i");
    for (const [key,f] of Object.entries(board.facts)) {
      if (!refs.has(key.split(".")[0].toLowerCase())) continue;
      const name=(old?f.prior:f.current)?.net || "";
      if (speech.directionNet.test(name)) matches.push([key,expr.exec(name.toLowerCase())]);
    }
    if (matches.length!==2 || matches.some(m=>!m[1])) return [];
    const [[a,u],[b,v]]=matches;
    return a.split(".")[0]===b.split(".")[0] && u[2]!==v[2] && u[1]===v[1] && u[3]===v[3] ?
      [a,b].sort() : [];
  }
  function directionHint(words,old) {
    // Candidates are copied from this snapshot. No pin, row or direction
    // assignment is implied, including when there is only one such label.
    let direction=speech.direction.exec(words);
    if (!direction && new RegExp(groupRules.locate,"i").test(words)) {
      direction=new RegExp(groupRules.direction,"i").exec(words);
      if (direction) {
        const labels=new Set(board.allPads.map(k=>board.facts[k].current.net?.toLowerCase()));
        const names=(words.match(new RegExp(groupRules.token,"gi"))||[]).map(n=>n.toLowerCase());
        if (new Set(names.filter(n=>labels.has(n))).size>=2) return;
      }
    }
    if (!direction) return;
    const refs=t=>new Set((t.toLowerCase().match(new RegExp(data.spoken.ref,"g"))||[]).filter(r=>!isStep.test(r)));
    const all=refs(words);
    if (!all.size && new RegExp(data.selector.guards.CODE,"i").test(words)) return;
    const prefix=refs(words.slice(0,direction.index));
    const owner=speech.directionOwner.exec(words.slice(direction.index+direction[0].length));
    if (owner && all.has(owner[1].toLowerCase())) prefix.add(owner[1].toLowerCase());
    const target=prefix.size?prefix:all;
    const parts=new Set(board.allPads.map(k=>k.split(".")[0]).filter(r=>target.has(r.toLowerCase())));
    let message="方向描述不能确定真实收发端或唯一焊盘。";
    const options=[];
    if (parts.size===1 && target.size===1 && !old &&
        (words.match(new RegExp(data.spoken.direction,"gi"))||[]).length===1) {
      const [ref]=parts;
      const names=[...new Set(board.allPads.filter(k=>k.split(".")[0]===ref).map(k=>board.facts[k].current.net)
        .filter(n=>n && speech.directionNet.test(n)))].sort();
      if (names.length) message+="当前图纸中 "+ref+" 的相关网名有 "+names.slice(0,4).join("、")+(names.length>4?"等。":"。");
      for (const label of names.slice(0,4)) {
        const keys=board.allPads.filter(k=>k.split(".")[0]===ref &&
          (board.facts[k].current.net||"").toLowerCase()===label.toLowerCase());
        if (keys.length===1 && /^[a-zA-Z][a-zA-Z0-9_]*\.[a-zA-Z0-9_]+$/.test(keys[0]))
          options.push([label,keys[0]]);
      }
    }
    const error=new DirectionRequest(message+"请注明版本、插座位号和完整网名或脚号。");
    error.options=options;
    throw error;
  }
  function addPeers(words,refs,mates,old,now) {
    const target=peerOwner(words);
    if (!target || !refs.length) return;
    const keys=[...new Set(refs.map(([,k])=>k))],owners=new Set(keys.map(k=>k.split(".")[0].toLowerCase()));
    if (owners.has(target) && owners.size>1) return;
    if (speech.negative.test(words))
      throw new Error("不能从不导通的条件推定唯一焊盘，请明确写出两个脚号。");
    if (owners.size!==1 || owners.has(target) || (keys.length>1 && !speech.distribute.test(words)))
      throw new Error("同网脚的起点或目标不明确，请写出完整焊盘号。");
    const sides=old?(now?["prior","current"]:["prior"]):["current"];
    for (const key of keys) {
      const found=new Set();
      for (const side of sides) {
        const net=board.facts[key]?.[side]?.net;
        const other=Object.keys(board.facts).filter(k=>k.split(".")[0].toLowerCase()===target &&
          net && board.facts[k][side]?.net===net);
        if (other.length!==1) throw new Error("不能按网名确定唯一的另一端，请核对目标位号和脚号。");
        found.add(other[0]);
      }
      if (found.size!==1) throw new Error("两版的同网焊盘不一致，请明确指定位号和脚号。");
      const [peer]=found;
      refs.push([words.length,peer]);
      mates.push([key,peer]);
    }
  }
  const pinRules=Object.fromEntries(Object.entries(data.pinGroups).map(([k,p])=>[k,new RegExp(p,"i")]));
  const pinMatches=(key,text)=>[...text.matchAll(new RegExp(data.pinGroups[key],"gi"))];
  function dropContact(text,edit) {
    const g=pinRules,left=text.slice(0,edit.index),rest=text.slice(edit.index+edit[0].length);
    const named=pinMatches("address",left);
    if (!named.length) return text;
    const invalid="不能确定要去掉的焊盘，请明确列出需要保留的焊盘。",end=m=>m.index+m[0].length;
    let first=named[0].index,last=end(named[named.length-1]),keys;
    const slots=pinSlots(left);
    if (named.length===1 && slots.length===1 && !named[0][0].includes(".")) {
      const [[m,nums]]=slots;
      first=Math.min(first,m.index);
      last=Math.max(last,end(m));
      keys=nums.map(n=>named[0][0]+"."+n);
    } else if (!slots.length && named.every((m,i)=>m[0].includes(".") &&
               (!i || g.memberGap.test(left.slice(end(named[i-1]),m.index))))) keys=named.map(m=>m[0]);
    else throw new Error(invalid);
    const rank=(edit[1]||edit[2]).toLowerCase(),idx=["first","第一","第1"].includes(rank)?0:
      ["second","第二","第2"].includes(rank)?1:["third","第三","第3"].includes(rank)?2:keys.length-1;
    if (keys.length<2 || idx>=keys.length || new Set(keys.map(k=>k.toLowerCase())).size!==keys.length)
      throw new Error(invalid);
    keys.splice(idx,1);
    const repeated=pinMatches("address",rest).map(m=>m[0].toLowerCase());
    if (repeated.length && (repeated.length!==keys.length || repeated.some((k,i)=>k!==keys[i].toLowerCase())) ||
        pinSlots(rest).length) throw new Error(invalid);
    return left.slice(0,first)+(repeated.length?"":keys.join("、"))+left.slice(last)+rest;
  }
  function restatedPair(before,rest) {
    const g=pinRules;
    if (g.address.test(rest) || g.uncertain.test(rest) || g.disputedNumber.test(rest)) return false;
    const units=pinSlots(rest);
    if (units.length!==1 || units[0][1].length!==1) return false;
    const [[unit,nums]]=units,lead=rest.slice(0,unit.index),tail=rest.slice(unit.index+unit[0].length);
    if (!g.bothBefore.test(lead) && !(/^[ ,:]*$/.test(lead) && g.bothAfter.test(tail))) return false;
    const prior=expanded(before),pads=prior.match(new RegExp(data.pad,"gi"))||[];
    return pads.length===2 && new Set(pads.map(key=>key.split(".")[0].toLowerCase())).size===2 &&
      !pinSlots(prior).length && pads.every(key=>key.split(".")[1]===nums[0]) &&
      !g.otherNumber.test(tail) && !g.range.test(tail);
  }
  // Retain an owner only when a correction has exactly one antecedent.
  // This pass never changes the input to classification or bench safety.
  function contactFocus(text,pool) {
    const g=pinRules,end=m=>m.index+m[0].length;
    text=text.normalize("NFKC").replace(/’/g,"'");
    if (new RegExp(data.selector.guards.CODE,"i").test(text)) return text;
    text=editMembers(text);
    if (g.either.test(text)) text=text.replace(new RegExp(data.pinGroups.either,"gi"),
      (all,verb,left,literalLeft,right,literalRight,index)=>{
        const tail=text.slice(index+all.length).split(/[,;.!?。]/)[0];
        return Boolean(literalLeft)===Boolean(literalRight) && g.property.test(tail) &&
          !g.eitherMeasure.test(tail) && !g.uncertain.test(text)?verb+" "+left+" and "+right:all;
      });
    const edit=g.dropRank.exec(text);
    if (edit) return dropContact(text,edit);
    const omit=g.omitThen.exec(text);
    if (omit && !g.address.test(text.slice(0,omit.index))) {
      if ([...text.slice(end(omit)).matchAll(new RegExp(data.pad,"gi"))].some(m=>m[1].toLowerCase()===omit[1].toLowerCase()))
        throw new Error("同一个焊盘同时被指定和排除，请核对脚号。");
      text=text.slice(0,omit.index)+" "+text.slice(end(omit));
    }
    for (const cue of pinMatches("reset",text).reverse()) {
      const before=text.slice(0,cue.index),old=pinMatches("address",before);
      let rest=text.slice(end(cue));
      if (!old.length || g.additive.test(rest) || g.incompatible.test(before)) continue;
      const names=pinMatches("address",rest);
      let slots=pinSlots(rest);
      if (!names.length && !slots.length && !g.turn.test(cue[0])) {
        if (speech.direction.test(rest)) return rest.replace(/^[ ,;。!?:—–]+/,"");
        const amended=g.amendNumbers.exec(rest) || g.amendSpan.exec(rest);
        if (amended && (new RegExp(data.pad).test(before) || pinSlots(before).length)) {
          rest="pins "+amended[1].replace(new RegExp(data.pinGroups.ellipsis,"g"),"")+rest.slice(end(amended));
          slots=pinSlots(rest);
        } else if (g.amendDigit.test(rest)) throw new Error("更正后的脚号不明确，请写出完整焊盘号。");
      }
      const items=names.concat(slots.map(([m])=>m));
      if (!items.length) continue;
      const start=Math.min(...items.map(m=>m.index)),stop=Math.max(...items.map(end));
      if (g.turn.test(cue[0]) && !g.immediate.test(rest) && !g.replacement.test(rest.slice(0,stop+24))) continue;
      if (g.uncertain.test(rest)) throw new Error("更正后的焊盘仍不确定，请写出完整位号和脚号。");
      const owners=new Set(old.map(m=>m[0].split(".")[0].toLowerCase()));
      if (old.length===2 && restatedPair(before,rest)) return before+", "+rest;
      if (!names.length && owners.size!==1) throw new Error("更正后的脚号缺少唯一位号，请写出完整焊盘号。");
      const same=g.inheritedNumber.exec(rest);
      if (same) {
        const units=pinSlots(before),invalid="同号脚缺少唯一的前置脚号，请写出完整焊盘号。";
        if (old.length!==1 || names.length!==1 || slots.length || g.dotList.test(before) || speech.slots.test(before) || (units.length &&
            (old[0][0].includes(".") || units.length!==1 || units[0][1].length!==1))) throw new Error(invalid);
        const num=units.length?units[0][1][0]:old[0][0].split(".")[1];
        if (!num) throw new Error(invalid);
        findKey(old[0][0].split(".")[0]+"."+num,pool);
        return rest.slice(0,same.index)+(same[1]||same[2])+"."+num+rest.slice(end(same));
      }
      const simple=g.request.test(rest.slice(0,start)) && g.ordinalTail.test(rest.slice(stop));
      if (old.length>1 && !g.exclusive.test(text.slice(cue.index)) && names.length<2) {
        if (!names.length) throw new Error("多个焊盘不能确定要改哪一个，请列出完整焊盘号。");
        continue;
      }
      if (simple && old.length===1) {
        const units=pinSlots(before);
        if (units.length<=1) {
          const lo=units.length?Math.min(old[0].index,units[0][0].index):old[0].index;
          const hi=units.length?Math.max(end(old[0]),end(units[0][0])):end(old[0]);
          return before.slice(0,lo)+(names.length?"":old[0][0].split(".")[0]+" ")+rest.slice(start,stop)+before.slice(hi);
        }
      }
      const prefix=before.split(/[,;。!?]/);
      const lead=prefix.length>1 && !g.address.test(prefix[0]) && !pinSlots(prefix[0]).length?prefix[0]+", ":"";
      if (!names.length) rest=rest.replace(new RegExp(data.pinGroups.inheritedOwner,"gi")," ");
      return lead+(names.length?"":old[0][0].split(".")[0]+", ")+rest.replace(/^[ ,;。!?:—–]+/,"");
    }
    return text;
  }
  function pinPronoun(words,m) {
    return m[0].trimStart().startsWith("一") && pinRules.pronoun.test(words.slice(0,m.index).trimEnd());
  }
  function pinGroupTail(words,numbered) {
    const owners=new Set(numbered.map(([,key])=>key.split(".")[0].toLowerCase()));
    if (owners.size) for (const rule of ["inOrder","directAdjective"]) {
      words=words.replace(new RegExp(data.pinGroups[rule],"gi"),(all,owner)=>
        owners.has(owner.toLowerCase()) && !isUpperName(all.slice(owner.length))?
          owner+"·".repeat(all.length-owner.length):all);
    }
    if (owners.size<2) return words;
    words=words.replace(new RegExp(data.pinGroups.bridge,"gi"),(all,left,pad,join,group)=>{
      const refs=group.toLowerCase().match(new RegExp(data.spoken.ref,"g"))||[];
      return refs.every(r=>owners.has(r)) ? left+"·".repeat(join.length)+group : all;
    });
    return words.replace(new RegExp(data.pinGroups.tail,"gi"),(all,group,verb)=>{
      const refs=group.toLowerCase().match(new RegExp(data.spoken.ref,"g"))||[];
      if (verb===verb.toLowerCase() && refs.every(r=>owners.has(r)))
        return all.slice(0,-verb.length)+"·".repeat(verb.length);
      return all;
    });
  }
  function pinSlots(words,bound=[]) {
    const g=pinRules, all=k=>new RegExp(data.pinGroups[k],"gi"), end=m=>m.index+m[0].length;
    const slots=[];
    for (let m of words.matchAll(all("slots"))) {
      if (bound.some(([lo,hi])=>lo<m.index && m.index<hi && hi<end(m))) {
        for (const [lo,hi] of bound) if (m.index<lo && lo<end(m) && end(m)<hi) {
          const pattern=all("slots");
          pattern.lastIndex=lo;
          const suffix=pattern.exec(words);
          if (suffix && suffix.index===lo && end(suffix)===end(m)) { m=suffix; break; }
        }
      }
      const before=words.slice(0,m.index);
      if (pinPronoun(words,m) || g.order.test(before) ||
          (g.shorthand.test(m[0]) && !g.labelOwner.test(before))) continue;
      if (g.numberedEntry.test(m[0]) && !g.entryOwner.test(before) && !g.entryAfter.test(words.slice(end(m)))) continue;
      if (g.invalidNext.test(words.slice(end(m)))) throw new Error("脚号格式有误，请核对位号和脚号。");
      const nums=(m[0].match(all("digit"))||[]).map(numberOf);
      const count=(g.countable.test(m[0]) && g.orderCount.exec(before)) ||
        (g.numberedEntry.test(m[0]) && g.entryCount.exec(before));
      if (count && numberOf(count[1])!==String(nums.length) && !g.range.test(words.slice(end(m))))
        throw new Error("指定脚数与所列脚号不一致。");
      if (nums.length!==2 && g.twoPins.test(m[0])) throw new Error("指定脚数与所列脚号不一致。");
      if (nums.length) slots.push([m,nums]);
    }
    return slots;
  }
  function pinGroups(words,pool,numbered,bound) {
    // Same scopes as pin_groups.py. No implicit pairing across lists.
    const g=pinRules, all=k=>new RegExp(data.pinGroups[k],"gi");
    const end=m=>m.index+m[0].length, pad=new RegExp(data.pad,"i");
    const refs=[...words.matchAll(new RegExp(data.spoken.ref,"gi"))].filter(r=>words[r.index-1]!=="." &&
      (!isStep.test(r[0].toLowerCase()) || pool.some(key=>key.split(".")[0].toLowerCase()===r[0].toLowerCase())));
    const slots=pinSlots(words,bound);
    const hits=[],consumed=new Set();
    const span=g.reverseSpan.exec(words);
    if (span && (span[3].toLowerCase()!=="to" || /s$/i.test(span[1]) || speech.each.test(words))) {
      const nums=[span[2],span[4]].map(numberOf);
      if (refs.length!==1 || pad.test(words) || slots.some(([m])=>m.index<span.index || m.index>=end(span)) ||
          nums.some(n=>!/^[1-9][0-9]{0,14}$/.test(n)) ||
          [g.otherNumber,g.alternative,g.invalidNext].some(pattern=>pattern.test(words.slice(end(span)))))
        throw new Error("请写出单个位号及完整的数字脚号范围。");
      const [lo,hi]=nums.map(Number),step=lo<hi?1:-1;
      if (lo===hi || Math.abs(hi-lo)>=pool.length) throw new Error("指定脚号范围与焊盘列表不符。");
      for (let n=lo;n!==hi+step;n+=step) hits.push([span.index,span[5]+"."+n]);
      return hits;
    }
    if (!slots.length) return hits;
    const assigned=new Set(numbered.map(([,k])=>k.split(".")[0].toLowerCase()));
    const ambiguous="多个位号和脚号不能唯一配对，请逐个写出位号和脚号。";
    function bind(pos,owners,nums) {
      if (new Set(owners.map(r=>r.toLowerCase())).size!==owners.length || new Set(nums).size!==nums.length)
        throw new Error("重复的位号或脚号，请逐个写出不同的焊盘。");
      for (const r of owners) for (const n of nums) hits.push([pos,r+"."+n]);
    }
    if (refs.length && (speech.orElse.test(words) || slots.some(([m])=>g.alternative.test(words.slice(end(m))))))
      throw new Error("有多个备选焊盘，请明确指定要核对的脚号。");
    for (const group of words.matchAll(all("owners"))) {
      const owners=refs.filter(r=>group.index<=r.index && r.index<end(group)).map(r=>r[0]);
      if (owners.length<2 || (slots.length>1 && owners.every(r=>assigned.has(r.toLowerCase())))) continue;
      const candidates=[];
      for (const [m,nums] of slots) {
        const first=end(m)<=group.index;
        const gap=(first?words.slice(end(m),group.index):words.slice(end(group),m.index)).trim();
        const pos=Math.min(m.index,group.index);
        const prefix=words.slice(0,pos),suffix=words.slice(Math.max(end(m),end(group)));
        if (first && g.otherOwner.test(suffix)) continue;
        if (first && g.after.test(gap) && bound.some(([lo,hi])=>lo<m.index && hi>=end(m)))
          throw new Error(ambiguous);
        const distributed=g.each.test(gap) || (first && g.both.test(gap)) ||
          (!first && g.leading.test(prefix)) || g.trailing.test(suffix);
        if (!(first?g.after:g.before).test(gap)) {
          if (refs.length!==owners.length || slots.length!==1 || pad.test(words)) continue;
          if (!(distributed || g.both.test(gap) || g.both.test(prefix) || g.both.test(suffix) ||
                (first && g.reverse.test(words.slice(0,group.index))))) continue;
        }
        candidates.push([m,nums,pos,gap,distributed,suffix]);
      }
      if (candidates.length>1) throw new Error(ambiguous);
      if (!candidates.length) continue;
      const [m,nums,pos,gap,distributed,suffix]=candidates[0];
      if (consumed.has(m.index) || (nums.length>1 && (!distributed || /号 *(?:和|与|、|,)/.test(m[0]))))
        throw new Error(ambiguous);
      if (owners.length!==2 && (g.both.test(gap) || g.leadingBoth.test(words.slice(0,pos)) ||
          g.trailingBoth.test(suffix))) throw new Error("指定两端与所列位号数不一致。");
      for (const claim of gap.matchAll(all("count"))) {
        if ((claim[1]==="两"?"2":numberOf(claim[1]))!==String(owners.length))
          throw new Error("所列位号数与指定插座数不一致。");
      }
      if (g.otherNumber.test(suffix) || g.range.test(words.slice(end(m))) ||
          speech.keyNote.test(suffix.replace(/^ *(?:on|at) +/i,""))) throw new Error(ambiguous);
      consumed.add(m.index);
      bind(pos,owners,nums);
    }
    for (const [m,nums] of slots) {
      if (consumed.has(m.index)) continue;
      const before=words.slice(0,m.index),after=words.slice(end(m));
      if (nums.length>1 && g.entryOwner.test(before) && g.entryAfter.test(after)) throw new Error(ambiguous);
      if (g.sameBefore.test(before) || g.sameAfter.test(after)) {
        const earlier=[...new Set(numbered.filter(([pos])=>pos<m.index).map(([,pin])=>pin.split(".")[0]))];
        if (earlier.length!==1 || refs.some(r=>end(r)<=m.index && r[0].toLowerCase()!==earlier[0].toLowerCase()))
          throw new Error("同一插座缺少唯一的前置位号，请写出完整焊盘号。");
        bind(m.index,earlier,nums);
      } else if (refs.length===1 && slots.length===1 && !pad.test(words) &&
                 (nums.length>1 || (!numbered.length && g.label.test(m[0])))) {
        bind(m.index,[refs[0][0]],nums);
      } else if (refs.length===2 && end(refs[0])<=m.index && m.index<refs[1].index &&
                 (g.fan.test(after) || (speech.reference.test(after) && speech.peer.test(after)))) {
        if (!assigned.has(refs[0][0].toLowerCase()) && !pad.test(before)) bind(m.index,[refs[0][0]],nums);
      } else if ((consumed.size || (numbered.length && g.more.test(before))) &&
                 !bound.some(([lo,hi])=>lo<=m.index && end(m)<=hi)) throw new Error(ambiguous);
    }
    return hits;
  }
  function spokenHits(words,pool,numbered,bound) {
    // Enumerate only explicitly scoped groups. Numeric order must be proved
    // by the embedded pad list before interpreting first/last or a range.
    const find=k=>k==="number"?[...words.matchAll(new RegExp(data.spoken.number,"gi"))]
      .find(m=>!pinPronoun(words,m)):speech[k].exec(words);
    const position=n=>{
      const value=numberOf(n);
      if (!/^[0-9]{1,15}$/.test(value)) throw new Error("指定编号超出焊盘范围。");
      return Number(value);
    };
    const hits=[];
    const owners=t=>[...new Set((t.toLowerCase().match(new RegExp(data.spoken.ref,"g"))||[])
      .filter(r=>!isStep.test(r) || pool.some(p=>p.split(".")[0].toLowerCase()===r)))];
    for (const m of words.matchAll(new RegExp(data.spoken.doubleOwner,"gi"))) {
      if (m[1].toLowerCase()!==m[m.length-1].toLowerCase())
        throw new Error("同一脚号前后标注的位号不一致，请指定完整焊盘号。");
    }
    let refs=owners(words);
    if (refs.length===1 && changeRules.span.test(words) && !pinRules.reverseSpan.test(words) &&
        !new RegExp(data.selector.guards.CODE,"i").test(words)) {
      const keys=changeSpan(words,refs,pool,true);
      if (keys!==null) return keys.map(key=>[0,key]);
    }
    const groups=pinGroups(words,pool,numbered,bound);
    if (groups.length) return groups;
    const separate=new Set(numbered.map(([,k])=>k.toLowerCase())).size>1;
    if (find("listed") && peerOwner(words)) refs=refs.filter(r=>r!==peerOwner(words));
    const range=find("slots");
    if (range && (!["到","至","to"].includes(range[3].toLowerCase()) || find("each"))) {
      const start=position(range[2]),end=position(range[4]);
      if (start===end || Math.abs(end-start)>=pool.length)
        throw new Error("指定脚号范围与焊盘列表不符。");
      const step=end>start?1:-1;
      for (let n=start;n!==end+step;n+=step) hits.push([range.index,range[1]+"."+n]);
      return hits;
    }
    const span=[...words.matchAll(new RegExp(data.spoken.span,"gi"))].find(m=>owners(m[0]).length);
    if (!separate && span && find("number") && (span[2].toLowerCase()!=="to" || find("each"))) {
      if (refs.length!==2) throw new Error("位号范围之外还有其它位号，请逐个写出焊盘号。");
      const [lo,hi]=refs.map(s=>/^([a-z]+)([0-9]+)$/.exec(s));
      const family=find("family"),start=position(lo[2]),end=position(hi[2]);
      if (lo[1]!==hi[1] || (family && family[1].toLowerCase()!==lo[1]) ||
          lo[2].length>15 || hi[2].length>15 || Math.abs(end-start)>=pool.length)
        throw new Error("位号范围不能确定完整的焊盘列表，请逐个写出位号。");
      const width=lo[2].startsWith("0")||hi[2].startsWith("0")?lo[2].length:1;
      const step=end>=start?1:-1;
      const run=Array.from({length:Math.abs(end-start)+1},(_,i)=>lo[1]+String(start+step*i).padStart(width,"0"));
      if (run[0]!==refs[0] || run[run.length-1]!==refs[1])
        throw new Error("位号范围的编号格式不一致，请逐个写出位号。");
      refs=run;
    } else if (numbered.length || refs.length!==1) return hits;
    const [edge,count,last,whole,reverse]=["edge","count","last","whole","reverse"].map(find);
    let m=find("listed")||find("number");
    if (m && !(edge || count || last || reverse)) {
      const nums=m.slice(1).filter(Boolean).map(numberOf);
      if (refs.length>1 && nums.length!==1) throw new Error("多个位号和脚号不能唯一配对，请逐个写出位号和脚号。");
      const pos=span?Math.min(span.index,m.index):m.index;
      for (const ref of refs) for (const n of nums) hits.push([pos,ref+"."+n]);
      return hits;
    }
    m=edge||reverse||count||last||whole;
    if (!m) return hits;
    if (refs.length!==1 || (words.match(new RegExp(data.spoken.count,"gi"))||[]).length>1)
      throw new Error("多组焊盘范围不能唯一配对，请逐个写出位号和脚号。");
    const ref=refs[0];
    let slots=pool.filter(k=>k.split(".")[0].toLowerCase()===ref).map(k=>k.split(".")[1]);
    if (!slots.length || slots.some(n=>!/^[1-9][0-9]{0,14}$/.test(n)))
      throw new Error("该位号没有明确的数字脚序，请指定完整焊盘号。");
    slots.sort((a,b)=>Number(a)-Number(b));
    if (edge || count || last || reverse) {
      if (slots.some((n,i)=>Number(n)!==i+1)) throw new Error("脚号不连续，不能按首尾推断焊盘。");
      if (edge) {
        if (slots.length<2) throw new Error("该位号缺少两个不同的首尾焊盘。");
        slots=[slots[0],slots[slots.length-1]];
      } else if (reverse) {
        const pos=position(reverse[1]||reverse[2]);
        if (!(pos>0 && pos<=slots.length)) throw new Error("指定脚号超出该位号的焊盘范围。");
        slots=[slots[slots.length-pos]];
      } else if (count) {
        const size=count[2]==="两"?2:position(count[2]);
        if (!(size>0 && size<=slots.length)) throw new Error("指定脚数超出该位号的焊盘范围。");
        slots=["头","前","first"].includes(count[1].toLowerCase())?slots.slice(0,size):slots.slice(-size);
      } else slots=slots.slice(-1);
    } else if (whole[1] && position(whole[1])!==slots.length)
      throw new Error("指定脚数与该位号的焊盘总数不一致。");
    for (const n of slots) hits.push([m.index,ref+"."+n]);
    return hits;
  }
  function sameContacts(part,pool,numbered,refs,mates) {
    let remaining=part;
    for (const pattern of ["mate","sameBefore"]) {
      for (const m of remaining.matchAll(new RegExp(data.spoken[pattern],"gi"))) {
        const earlier=[...new Set(numbered.filter(([pos])=>pos<m.index).map(([,key])=>key))];
        if (!earlier.length && pattern==="mate" && /same +pin /i.test(m[0])) continue;
        if (new Set(earlier.map(k=>k.split(".")[0].toLowerCase())).size!==1 ||
            (earlier.length>1 && !speech.each.test(part) && !/mates|counterparts|同号各/i.test(part)))
          throw new Error("同号脚缺少唯一的前置脚号，请写明两端的位号和脚号。");
        for (const pin of earlier) {
          const other=findKey(m[1]+"."+pin.split(".")[1],pool);
          if (other===pin) throw new Error("同号脚指向同一焊盘，请写出两个不同的焊盘。");
          mates.push([pin,other]);
          refs.push([m.index,other]);
        }
        remaining=remaining.slice(0,m.index)+" ".repeat(m[0].length)+remaining.slice(m.index+m[0].length);
      }
    }
    return remaining;
  }
  function expandPadNames(words,pool,direct=false) {
    // Match the physical key and check for a conflicting net on this component.
    const result=words.replace(new RegExp(data.padNames.contact,"gi"),(match,...groups)=>{
      const ref=groups[0]||groups[7], label=groups.slice(1,7).find(Boolean);
      if (direct && match.length!==words.length) return match;
      if (label==="a" && /\ba +(?:pin|pad|contact|terminal)\b/.test(match)) return match;
      const pins=[];
      for (const name of label.replace(/ /g,"").split("/")) {
        const key=ref+"."+name, hits=pool.filter(p=>p.toLowerCase()===key.toLowerCase());
        const nets=Object.keys(board.facts).filter(p=>p.split(".")[0].toLowerCase()===ref.toLowerCase() &&
          (direct?["current"]:["current","prior"]).some(side=>
            board.facts[p][side]?.net?.toLowerCase()===name.toLowerCase()));
        if (!hits.length && !label.includes("/") && !new RegExp(data.padNames.physical,"i").test(match) &&
            (nets.length || isStep.test(ref.toLowerCase()) ||
            (/^[a-z]{2,}$/i.test(name) && name!==name.toUpperCase()))) return match;
        if (hits.length!==1 || nets.some(p=>!hits.includes(p)))
          throw new Error("不能唯一确定焊盘 "+key+"，请核对图纸并写出完整焊盘号或位号@网名。");
        if (pins.includes(hits[0]))
          throw new Error("重复脚号或位号不明确，请逐个写出完整焊盘号。");
        pins.push(hits[0]);
      }
      return pins.join("/");
    });
    if (result!==words && new RegExp(data.padNames.unbound,"i").test(result))
      throw new Error("位号或脚号不明确，请逐个写出完整焊盘号。");
    return result;
  }
  function normalizeContactList(part,validate=true,comparison=false) {
    for (const [i,[from,to]] of groupRules.changeRewrites.entries()) {
      if (!i && !comparison && new RegExp(data.padPair,"i").test(part)) continue;
      part=part.replace(new RegExp(from,"gi"),to);
    }
    part=part.replace(new RegExp(data.pinGroups.listedCount,"gi"),(all,list,n)=>{
      const count=n==="两"?"2":numberOf(n);
      if (validate && count!==String(pinMatches("digit",list).length))
        throw new Error("指定脚数与所列脚号不一致。");
      return list;
    }).replace(new RegExp(data.pinGroups.listTail,"gi"),"$1")
      .replace(new RegExp(data.pinGroups.measure,"gi"),"$1· ")
      .replace(new RegExp(data.pinGroups.dotList,"gi"),(all,owner,nums)=>
        owner+" pins "+nums.replace(new RegExp(data.pinGroups.ellipsis,"g"),""))
      .replace(new RegExp(data.pinGroups.markList,"gi"),"pins ")
      .replace(new RegExp(data.pinGroups.hyphen,"gi"),"$1 ")
      .replace(new RegExp(data.pinGroups.hyphenOwner,"gi"),"$1 ")
      .replace(new RegExp(data.pinGroups.hash,"gi"),"pin ")
      .replace(new RegExp(data.pinGroups.same,"gi"),"same-numbered $1 ");
    if (validate && pinRules.invalid.test(part)) throw new Error("脚号格式有误，请核对位号和脚号。");
    if (validate && (pinRules.crossRange.test(part) || pinRules.unboundChoice.test(part)))
      throw new Error("脚号范围或备选焊盘不明确，请逐个写出位号和脚号。");
    return part;
  }
  function standaloneContacts(words) {
    const head=pinRules.directOwner.exec(words);
    for (const expr of [data.pinGroups.slots,groupRules.change.span]) {
      if (head) {
        if (new RegExp("^(?:"+expr+")$","i").test(words.slice(head[0].length))) return true;
      } else {
        const part=new RegExp("^(?:"+expr+")","i").exec(words);
        if (part && pinRules.directEnd.test(words.slice(part[0].length))) return true;
      }
    }
    return false;
  }
  function normalizedPins(word) {
    return normalizeContactList(references(word));
  }
  function onlyNetPair(words) {
    const refs=new Set(subjectMatches("owner",words).map(m=>m[0].toLowerCase()));
    if(!refs.size || subjectRules.memberPad.test(words) || subjectRules.stepToken.test(words) ||
       words.includes("@") || pinRules.slots.test(words)) return false;
    if(Object.keys(board.facts).some(k=>refs.has(k.split(".")[0].toLowerCase()))) return false;
    const names=new Set(board.allPads.map(k=>(board.facts[k].current.net||"").toLowerCase()));
    return [...refs].every(r=>names.has(r)) &&
      [...words.toLowerCase().matchAll(new RegExp(data.netPair,"g"))].some(([,a,b])=>names.has(a) && names.has(b));
  }
  function namedPads(word, all=false, byNet=false, mates=null, withinNote=false) {
    const pool=all?Object.keys(board.facts):board.allPads;
    if(byNet && !all && mates===null && !withinNote && onlyNetPair(word.normalize("NFKC"))) return [];
    let question=contactFocus(contactVersions(word),pool),limits=null;
    if (byNet && !all && mates===null && !withinNote) [question,limits]=coverageLimits(question);
    if (mates===null) mates=[];
    let part=normalizedPins(question);
    part=expandPadNames(part,pool);
    let refs=[];
    for (const [,pin,number] of part.matchAll(new RegExp(data.padClaim,"gi"))) {
      const n=numberOf(number);
      if (pin.split(".")[1].toLowerCase()!==n.toLowerCase())
        throw new Error("括注的脚号与焊盘不对应，请核对脚号。");
    }
    for(const m of part.matchAll(new RegExp(data.pad,"gi"))){
      if(pool.includes(m[1]) || !/^V[0-9]+\.[0-9]+$/i.test(m[1])) refs.push([m.index,m[1]]);
    }
    const bound=[];
    for (const [match,keys] of numericForms(part)) {
      bound.push([match.index,match.index+match[0].length]);
      const note=new RegExp("^"+data.pinNote,"i").exec(part.slice(match.index+match[0].length));
      if (note && (keys.length!==1 || keys[0].split(".")[1]!==numberOf(note[1])))
        throw new Error("括注的脚号与焊盘不对应，请核对脚号。");
      for (const key of keys) refs.push([match.index,key]);
    }
    refs=spokenHits(part,pool,refs,bound).concat(refs);
    refs.sort((a,b)=>a[0]-b[0]);
    const numbered=refs.map(([pos,key])=>[pos,findKey(key,pool)]);
    refs=numbered.slice();
    let remaining=sameContacts(part,pool,numbered,refs,mates);
    if (byNet) {
      remaining=pinGroupTail(remaining,numbered);
      let old=new RegExp(data.priorWords,"i").test(part), now=new RegExp(data.currentWords,"i").test(part);
      for (const m of part.matchAll(new RegExp(data.revision,"gi"))) {
        if (new RegExp("^"+data.revArticle).test(part.slice(m.index))) continue;
        const tag=m.slice(1).join("").toLowerCase();
        const matches=name=>name && [name,name.split("-").pop()].some(s=>s.toLowerCase()===tag);
        if (!matches(board.old) && !matches(board.current)) throw new Error("指定版本与所给图纸不符，请核对基准版和当前版。");
        old=old || matches(board.old);
        now=now || matches(board.current);
      }
      if (!withinNote && speech.noteHint.test(part)) checkNotes(part,old,now);
      if (numbered.length && pinRules.middle.test(remaining))
        throw new Error("中间焊盘与明确脚号不能混用，请逐个写出位号和脚号。");
      if (!numbered.length) directionHint(remaining,old);
      function resolve(ref,net,weak,fromPrior=old,fromCurrent=now) {
        const bound=side=>{
          let target=net.toLowerCase();
          if (!(side==="prior" && board.partial) && ["地线","接地","地网","ground"].includes(target)) {
            const names=[...new Set(Object.values(board.facts).map(f=>f[side]?.net).filter(Boolean))];
            if (names.includes("GND") && !names.some(n=>n!=="GND" &&
                (/gnd|ground|地/i.test(n) || n.normalize("NFKC").toLowerCase()==="gnd"))) target="gnd";
          }
          return Object.keys(board.facts).filter(key=>
            key.slice(0,key.lastIndexOf(".")).toLowerCase()===ref.toLowerCase() &&
            (board.facts[key][side]?.net||"").toLowerCase()===target);
        };
        const current=bound("current"),hits=fromPrior?bound("prior"):current;
        if (weak && !current.length && !hits.length && /^[A-Za-z]+$/.test(net) && net!==net.toUpperCase()) return null;
        if (fromPrior && fromCurrent && JSON.stringify(hits)!==JSON.stringify(current))
          throw new Error(ref+" 的 "+net+" 在两版中不能确定同一个脚，请指定脚号。");
        if (hits.length!==1) throw new Error(ref+" 不能按"+(fromPrior?"基准":"当前")+"网名 "+net+" 确定唯一焊盘，请改用明确脚号。");
        return hits[0];
      }
      const group=numbered.length?null:signalGroup(remaining,resolve);
      if (group) {
        refs.push(...group);
        remaining="";
      }
      const named=[];
      for (const m of remaining.matchAll(new RegExp(data.spoken.there,"gi"))) {
        const owners=new Set((remaining.slice(0,m.index).toLowerCase().match(new RegExp(data.spoken.ref,"g"))||[])
          .filter(r=>!isStep.test(r)));
        if (owners.size!==1) throw new Error("代词不能确定唯一的位号，请直接指定焊盘号。");
        refs.push([m.index,resolve([...owners][0],m[1],false)]);
        remaining=remaining.slice(0,m.index)+" ".repeat(m[0].length)+remaining.slice(m.index+m[0].length);
      }
      for (const [pattern,relation] of data.relations) for (const match of remaining.matchAll(new RegExp(pattern,"gi"))) {
        let [,ref,second,third]=match;
        if (relation==="route") [ref,second,third]=[second,third,ref];
        if (relation!=="replace" && [ref,second].some(r=>isStep.test(r.toLowerCase()) &&
            !board.allPads.some(k=>k.split(".")[0].toLowerCase()===r.toLowerCase()))) continue;
        if (relation==="replace") {
          refs.push([match.index,resolve(ref,second,false,false,true)]);
          refs.push([match.index,resolve(ref,third,false,true,false)]);
        } else {
          const pair=[resolve(ref,third,false),resolve(second,third,false)];
          const tail=remaining.slice(match.index+match[0].length);
          const focus=speech.visit.test(tail) && speech.focus.exec(tail);
          if (!focus || focus[1].toLowerCase()!==third.toLowerCase() ||
              ![ref.toLowerCase(),second.toLowerCase()].includes(focus[2].toLowerCase()))
            for (const key of pair) refs.push([match.index,key]);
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
        parts=parts.filter(r=>!isStep.test(r.toLowerCase()) ||
          board.allPads.some(p=>p.split(".")[0].toLowerCase()===r.toLowerCase()));
        const nets=groups.slice(3).filter(Boolean);
        if (nets.length===1 && isStep.test(nets[0].toLowerCase()) &&
            !new RegExp("@|网名|信号|网络|"+data.signalLabel,"i").test(match[0]) &&
            !Object.values(board.facts).some(p=>["current","prior"].some(side=>
              p[side]?.net?.toLowerCase()===nets[0].toLowerCase()))) continue;
        const number=n=>Object.prototype.hasOwnProperty.call(data.numbers,n.toLowerCase()) || /^[0-9]+(?:st|nd|rd|th)?$/i.test(n);
        if (parts.length>1 && nets.length>1) throw new Error("多个位号和网名不能唯一配对，请逐个写出位号和脚号。");
        if (nets.length>1 && new Set(nets.map(n=>n.toLowerCase())).size===1)
          throw new Error("两端指向同一焊盘，请提供两个不同的脚号。");
        if (nets.every(number) && (parts.length===1 || parts.every(r=>
            numbered.some(([,p])=>p.split(".")[0].toLowerCase()===r.toLowerCase())))) continue;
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
          if (parts.length===1 && nets.length===1 && net===net.toLowerCase() && speech.descriptor.test(net) &&
              /^ +pair\b/i.test(remaining.slice(match.index+match[0].length)) &&
              new Set(numbered.map(([,p])=>p).filter(p=>p.split(".")[0].toLowerCase()===ref.toLowerCase())).size===2) {
            if (Object.values(board.facts).some(p=>["current","prior"].some(side=>p[side]?.net?.toLowerCase()===net)))
              throw new Error("描述同时也是图纸上的网名，请分别指定焊盘号。");
            continue;
          }
          const key=resolve(ref,net,weak || role);
          if (key) {
            const note=new RegExp("^"+data.pinNote,"i").exec(remaining.slice(match.index+match[0].length));
            if (note) {
              const n=numberOf(note[1]);
              if (parts.length!==1 || nets.length!==1 || key.toLowerCase()!==(ref+"."+n).toLowerCase())
                throw new Error("括注的脚号与网名不能确定同一焊盘，请核对版本和脚号。");
            }
            const tail=remaining.slice(match.index+match[0].length);
            const keyNote=speech.keyNote.exec(tail.includes("(")?expanded(tail):tail);
            if (keyNote && key.toLowerCase()!==keyNote[1].toLowerCase())
              throw new Error("括注焊盘与网名不能确定同一脚，请核对版本和脚号。");
            named.push([match.index,net.toLowerCase()]);
            refs.push([match.index,key]);
          }
        }
      }
      refs.sort((a,b)=>a[0]-b[0]);
      addPeers(part,refs,mates,old,now);
    }
    refs.sort((a,b)=>a[0]-b[0]);
    const keys=[...new Set(refs.map(([,key])=>findKey(key,pool)))];
    if (byNet && !keys.length && speech.role.test(part) &&
        (part.toLowerCase().match(new RegExp(data.spoken.ref,"g"))||[]).some(r=>!isStep.test(r)))
      throw new Error("仅凭功能描述不能确定唯一焊盘，请写明图纸中的网名和位号或完整脚号。");
    if (keys.length && speech.orElse.test(part)) throw new Error("有多个备选焊盘，请明确指定要核对的脚号。");
    if (keys.length===1 && new RegExp(join,"i").test(part.slice(refs[0][0],refs[refs.length-1][0])))
      throw new Error("两端指向同一焊盘，请提供两个不同的脚号。");
    if (limits) {
      const kept=restrictContacts(keys,pool,...limits);
      if (!kept.length) throw new Error("限定范围内没有可查询的焊盘，请核对位号和脚号。");
      return kept;
    }
    return keys;
  }
  // Centres share one scale across the two drawings. Do not infer rotation
  // or mirror a bottom-side pad in this uncalibrated design coordinate view.
  function locator(request, expand) {
    const keys = [...new Set(request)];
    if (!keys.length) return;
    const facts = keys.map(k=>board.positions[k]);
    if (facts.some(p=>!p)) throw new Error("缺少目标焊盘的设计坐标，请重新生成快照。");
    const box = add(answer, "details", null, "locator");
    box.open = expand;
    add(box,"summary","设计坐标对照　·　"+keys.length+" 个焊盘");
    const tabs = add(box,"div",null,"actions tabs");
    const main = add(box,"div",null,"compareBody");
    const switches = [];
    function plot(parent, rows, key, which, frame) {
      const current = which==="current";
      const p=board.positions[key][which];
      const pane=add(parent,"div",null,"plane");
      const side=current?"当前":"基准", accent=current?"#71f6bf":"#ffbf61";
      add(pane,"div",side+"　"+(p ? p.name : "无对照点"),"sheetTitle");
      if(!p) {
        add(pane,"p",current?"当前文件无此焊盘":"没有可对照的旧坐标","absent");
        return;
      }
      function draw(parent, tag, attrs, text) {
        const node=doc.createElementNS(byId("boardMark").namespaceURI,tag);
        for (const k of Object.keys(attrs)) node.setAttribute(k,String(attrs[k]));
        if (text!==undefined) node.textContent=text;
        parent.append(node);
        return node;
      }
      const svg=draw(pane,"svg",{viewBox:"0 0 264 136",role:"img",
        "aria-label":side+"连接器焊盘中心图，"+key+"，X "+p.x+"，Y "+p.y+" 毫米"});
      const px=x=>132+(x-frame.x)*frame.scale;
      const py=y=>68-(y-frame.y)*frame.scale;
      for(const x of [20,76,132,188,244])
        draw(svg,"path",{d:"M"+x+" 14v108",stroke:"#234d48"});
      for(const y of [14,41,68,95,122])
        draw(svg,"path",{d:"M20 "+y+"h224",stroke:"#234d48"});
      for(const r of rows) {
        const other=r[which];
        if (other && r.key!==key)
          draw(svg,"circle",{cx:px(other.x),cy:py(other.y),r:2.65,fill:"#83a8a3"});
      }
      const x=px(p.x), y=py(p.y);
      draw(svg,"path",{d:"M"+x+" 10v116 M16 "+y+"h232",stroke:accent,"stroke-dasharray":"3 4",opacity:".55"});
      draw(svg,"circle",{cx:x,cy:y,r:8,fill:"#103e38",stroke:accent,"stroke-width":"2"});
      draw(svg,"circle",{cx:x,cy:y,r:3,fill:accent});
      add(pane,"strong",p.net||"未分配网络","locNet");
      const face={top:"顶面",bottom:"底面",both:"双面"}[p.face];
      add(pane,"div","X "+p.x+"　Y "+p.y+" mm · "+face,"locXY");
      add(pane,"div",p.source+" · 焊盘行 "+p.evidence.pad+" · 映射行 "+p.evidence.mapping,"locLine");
    }
    function select(key) {
      switches.forEach((b,i)=>b.setAttribute("aria-pressed",String(key===keys[i])));
      main.replaceChildren();
      const row=board.positions[key];
      const all=Object.values(board.positions).filter(v=>v.ref===row.ref);
      // Avoid a huge SVG for a dense connector. Keep the requested pad in
      // both drawings, and say when surrounding pads have been suppressed.
      const rows=all.length>256?[row]:all;
      const pts=rows.flatMap(r=>[r.prior,r.current]).filter(Boolean);
      const left=Math.min(...pts.map(p=>p.x)),right=Math.max(...pts.map(p=>p.x));
      const bottom=Math.min(...pts.map(p=>p.y)),top=Math.max(...pts.map(p=>p.y));
      const frame={x:(left+right)/2, y:(top+bottom)/2,
                   scale:Math.min(210/Math.max(.001,right-left),94/Math.max(.001,top-bottom))};
      add(main,"p",row.ref+" · "+(rows===all?"同一位号的焊盘中心":"仅显示所选焊盘中心")+
          " · X 向右，Y 向上。图中圆点不代表实际孔径。","quiet");
      const planes=add(main,"div",null,"planes");
      if(board.old) plot(planes,rows,key,"prior",frame);
      plot(planes,rows,key,"current",frame);
      if(row.delta) add(main,"p",row.text.split("\n").slice(-1)[0],"shiftLine");
      else if(!row.prior) add(main,"p",row.text.split("\n")[1],"shiftLine");
      add(main,"p",board.positionNote,"quiet");
    }
    for (const k of keys) switches.push(button(tabs,k,()=>select(k),"tiny"));
    select(keys[0]);
    return [board.positionNote,...facts.map(f=>f.text)];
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
  const selection=Object.fromEntries(Object.entries(data.checkSelection).map(([k,p])=>[k,new RegExp(p,"i")]));
  function checkOwners(words,pads,selected=[],netPair=null) {
    const references=referenceRows(words,pads);
    const refs = new Set(board.allPads.map(p=>p.split(".")[0].toUpperCase()));
    const owners=new Set(pads.map(p=>p.split(".")[0].toLowerCase()));
    if (netPair) for (const net of netPair) owners.add(net.toLowerCase());
    for (const key of pads) for (const side of ["current","prior"]) {
      const net=board.facts[key][side]?.net;
      if (net && !refs.has(net.toUpperCase())) owners.add(net.toLowerCase());
    }
    for (const m of words.matchAll(new RegExp(data.unbound,"gi"))) {
      if (owners.has(m[1].toLowerCase()) || isStep.test(m[1].toLowerCase())) continue;
      if (!pads.length) {
        const ref=m[1].toLowerCase(), belongs=p=>p.key.split(".")[0].toLowerCase()===ref;
        if (!selected.length || !selected.every(row=>row.pins.some(belongs)))
          throw new Error("位号缺少可核对的焊盘，请指定脚号或唯一网名。");
        if (selected.length>1 && selection.common.test(words)) {
          const common=selected[0].pins.filter(p=>selected.every(row=>row.pins.some(pin=>pin.key===p.key)));
          if (common.length!==1 || !belongs(common[0]))
            throw new Error("指定的位号没有唯一公共焊盘，请核对步骤和脚号。");
        }
      }
      if (pads.length && !references.length)
        throw new Error("另一端的位号没有对应脚号，请写出两个完整焊盘号。");
    }
    if (pads.length===1 && speech.unfinished.test(words) && !references.length)
      throw new Error("另一端缺少完整焊盘号，不能用其他点对的读数代替。");
    if (pads.length===1) for (const m of words.matchAll(new RegExp(data.spoken.bareEnd,"gi"))) {
      if (((m[2]===m[2].toUpperCase() && /[A-Z]/.test(m[2])) || /^[ .,]*$/.test(words.slice(m.index+m[0].length))) &&
          !isStep.test(m[2].toLowerCase()))
        throw new Error("另一端缺少完整焊盘号，不能用其他点对的读数代替。");
    }
    return references;
  }
  function referenceRows(words,pads) {
    const has=k=>speech[k].test(words)||selection[k].test(words);
    if (!pads.length || !has("reference")) return [];
    const pairs=board.topics.probes||{};
    const fixed=pads.filter(k=>Object.prototype.hasOwnProperty.call(pairs,k));
    if (!fixed.length) throw new Error("该焊盘在当前计划中没有双参照步骤。");
    const supplied=pads.filter(k=>!fixed.includes(k));
    if (fixed.length>1 && supplied.length) throw new Error("多个固定焊盘与参照点不能唯一配对，请逐对写明。");
    if (supplied.length) for (const pin of words.matchAll(new RegExp(data.pad,"gi"))) {
      const label=selection.roleBefore.exec(words.slice(0,pin.index)) ||
        selection.roleAfter.exec(words.slice(pin.index+pin[0].length));
      if (label) {
        const k=findKey(pin[1],board.allPads);
        const role=speech.previous.test(label[0]) || selection.previous.test(label[0])?1:0;
        if (supplied.includes(k) && k!==pairs[fixed[0]].anchors[role])
          throw new Error("标注的参照脚与当前计划的新旧参照不对应。");
      }
    }
    const roles=["current","previous"];
    const specific=roles.filter(has), dual=specific.length===2 || has("dual");
    const wanted=specific.length && !dual?specific:roles;
    const connector=k=>k.split(".")[0].toLowerCase();
    const owners=new Set(pads.map(connector)), aliases=new Set();
    for (const key of pads) for (const side of ["current","prior"])
      aliases.add((board.facts[key][side]?.net||"").toLowerCase());
    const other=new Set((words.toLowerCase().match(new RegExp(data.spoken.ref,"g"))||[])
      .filter(r=>!isStep.test(r) && !owners.has(r) && !aliases.has(r)));
    const rows=[], anchors=new Set();
    for (const pin of fixed) for (const role of wanted) {
      const pair=pairs[pin], anchor=pair.anchors[role==="previous"?1:0];
      if (supplied.length && !supplied.includes(anchor) && !dual) continue;
      const row=code(pair[role]);
      if (!row || ![pin,anchor].every(k=>row.pins.some(p=>p.key===k)) ||
           row.expected!==(role==="current"?"closed":"open"))
        throw new Error("参照步骤与当前计划的焊盘不一致，请核对计划。");
      anchors.add(anchor);
      rows.push(row);
    }
    const expected=new Set([...anchors].map(connector).filter(r=>!owners.has(r)));
    if (other.size && (other.size!==expected.size || [...other].some(k=>!expected.has(k))))
      throw new Error("指定的参照位号与计划不符，请核对参照脚号。");
    if (!rows.length || (supplied.length && (supplied.length!==anchors.size || supplied.some(k=>!anchors.has(k)))))
      throw new Error("指定焊盘与所选参照不符，不能用其他点对的读数代替。");
    return [...new Set(rows)];
  }
  function plannedPairs(groups,pads) {
    const used=new Set(), matches=[];
    for (const pair of groups) {
      const direct=board.cards.filter(s=>pair.every(k=>s.pins.some(p=>p.key===k)));
      if (pair[0]===pair[1] || direct.length!==1 || matches.includes(direct[0]))
        throw new Error("有重复点对或未单独测量的点对，请核对当前计划。");
      for (const p of pair) used.add(p);
      matches.push(direct[0]);
    }
    if (used.size!==pads.length || pads.some(p=>!used.has(p))) throw new Error("点对之外还有焊盘，请逐对写出对应脚号。");
    return matches;
  }
  function completeList(part,pads) {
    const tokens=part.match(new RegExp(data.selector.guards.CODE,"gi"))||[];
    if (!tokens.length && !pads.length && selection.unanchored.test(part))
      throw new Error("步骤序号缺少所属系列，请写出带 P 或 W 的编号。");
    if (!tokens.length) return part;
    const families=new Set(tokens.map(t=>t[0].toUpperCase()));
    const result=part.replace(new RegExp(data.checkSelection.abbreviated,"gi"),(match,first,rest,index)=>{
      if (families.size!==1 || pads.length || selection.pinOrCount.test(part.slice(index+match.length)))
        throw new Error("省略的编号可能属于不同步骤或焊盘，请逐个写出完整编号。");
      return first+rest.replace(/(?:# *)?[0-9]+/g,n=>first[0]+n);
    });
    let checked=result.replace(new RegExp(data.checkSelection.ordinalLabel,"gi"),(m,label,index)=>{
      const pos=stepMatches(result.slice(0,index)).length+1;
      if (listRank(label,tokens.length)!==pos || tokens.length<2 || tokens.length!==stepMatches(result).length)
        throw new Error("步骤顺序与编号列表不符，请逐项列出需要检查的完整编号。");
      return " ";
    });
    if (tokens.length>1 && selection.stationary.test(checked))
      checked=checked.replace(new RegExp(data.checkSelection.wholeRun,"gi")," ");
    const compact=checked.replace(new RegExp(data.selector.guards.CODE,"gi"),"P0");
    if (selection.relative.test(checked) || selection.partial.test(compact) ||
        (!pads.length && (selection.bareBefore.test(compact) || selection.loosePin.test(compact))))
      throw new Error("步骤位置或编号不明确，请逐个写出带 P 或 W 的完整步骤编号。");
    return result;
  }
  function rowNumbers(part,pads,original) {
    part=completeList(part,pads);
    const refs=new Set(board.allPads.map(p=>p.split(".")[0].toUpperCase()));
    const nets=new Set(pads.flatMap(k=>["current","prior"].map(s=>(board.facts[k][s]?.net||"").toUpperCase())));
    const names=new Set(), explicit=new Set();
    const stepId=stepKey;
    let prior;
    for (const m of stepMatches(part)) {
      const token=m[0].toUpperCase();
      if (nets.has(token)) {
        const prefix=part.slice(0,m.index);
        if (selection.netName.test(prefix)) continue;
        if (!selection.explicit.test(prefix))
          throw new Error(token+" 也是该焊盘的网名，请明确写出步骤或使用位号@网名。");
      }
      if (refs.has(token)) {
        if (pads.some(p=>p.split(".")[0].toUpperCase()===token)) continue;
        throw new Error(token+" 也是元件位号，请用右侧编号查步骤，或输入完整焊盘号。");
      }
      const id=stepId(token);
      if (selection.incomplete.test(part.slice(m.index+m[0].length)))
        throw new Error("步骤范围缺少完整终点，请写出两个步骤编号。");
      if (prior) {
        const gap=part.slice(prior.end,m.index);
        const lead=part.slice(0,prior.start);
        const transition=selection.switch.test(lead) ||
          (prior.id[0]!==id[0] && selection.go.test(lead) && selection.stationary.test(part) &&
           !selection.interval.test(part));
        if (selection.span.test(gap) && !(selection.transit.test(gap) && transition)) {
          if (id[0]!==prior.id[0] || Math.max(id.length,prior.id.length)>16)
            throw new Error("步骤范围需要同一组中的两个有效编号，请逐项核对。");
          const a=Number(prior.id.slice(1)), b=Number(id.slice(1));
          if (!a || !b || Math.abs(a-b)>=steps.size)
            throw new Error("步骤范围超出当前计划，请核对起止编号。");
          const d=b>=a?1:-1;
          for (let n=a+d; d>0?n<b:n>b; n+=d) names.add(id[0]+String(n).padStart(3,"0"));
        }
      }
      names.add(id);
      explicit.add(id);
      prior={id,start:m.index,end:m.index+m[0].length};
    }
    if (names.size && (selection.stationary.test(part) || selection.common.test(part))) {
      for (const m of part.matchAll(new RegExp(data.checkSelection.runCount,"gi"))) {
        const n=m.slice(1).find(Boolean);
        if ((["两","both"].includes(n.toLowerCase())?"2":numberOf(n))!==String(names.size))
          throw new Error("共用表笔的步骤数与所列编号不符，请核对步骤范围。");
      }
    }
    if (names.size>explicit.size) {
      const raw=original.normalize("NFKC"), items=stepMatches(raw);
      if (items.length===4 && !selection.exclude.test(raw) && !selection.omitClause.test(raw)) {
        const [a,b,c,d]=items;
        if (selection.span.test(raw.slice(subjectEnd(a),b.index)) && selection.span.test(raw.slice(subjectEnd(c),d.index)) &&
            selection.restart.test(raw.slice(subjectEnd(b),c.index)) &&
            ![a,b].some(m=>selection.omit.test(raw.slice(0,m.index)))) items.splice(0,2);
      }
      for (const m of items) {
        const id=stepId(m[0].toUpperCase());
        if (names.has(id) && (!explicit.has(id) || selection.omit.test(raw.slice(0,m.index))))
          throw new Error("步骤范围内还有被撤回或排除的编号，请逐项列出需要核对的步骤。");
      }
    }
    const unknown=[...names].find(n=>!steps.has(n));
    if (unknown) throw new Error("当前计划没有步骤 "+unknown+"。请核对上方样板或改用右侧编号。");
    return [...names].map(code);
  }
  function distributed(words,pads) {
    if (pads.length!==3) return [];
    const [a,b,c]=pads, forward=[[a,b],[a,c]], reverse=[[a,c],[b,c]];
    const hits=[...words.matchAll(new RegExp(data.pad,"gi"))];
    if (hits.length>3) return [];
    if (hits.length===3 && hits.every((m,i)=>m[1].toLowerCase()===pads[i].toLowerCase())) {
      const gaps=hits.slice(1).map((m,i)=>words.slice(hits[i].index+hits[i][0].length,m.index));
      const directed=gaps.map(g=>selection.arm.test(g));
      if (directed.every(Boolean)) {
        if (selection.split.test(gaps[1])) return forward;
        throw new Error("连续三个焊盘不能唯一配对，请分别列出每一对。");
      }
      if (selection.distribute.test(words)) {
        if (directed.some(Boolean)) return directed[0]?forward:reverse;
        const marked=gaps.map(g=>selection.marked.test(g));
        if (marked[0]!==marked[1]) return marked[0]?forward:reverse;
      }
    }
    if (hits.length && hits[0][1].toLowerCase()===a.toLowerCase() &&
        selection.repeat.test(words.slice(hits[0].index+hits[0][0].length))) return forward;
    if (speech.fan.test(words)) {
      const [first,second,last]=pads.map(k=>k.split(".")[0]);
      if (first!==second && second===last) return forward;
      if (first===second && second!==last) return reverse;
    }
    return [];
  }
  function isolationRows(words,pads,selected,netPair) {
    if (!pads.length && !selected.length && !netPair) return [];
    const rows=board.cards.filter(row=>row.expected==="open" &&
      (!netPair || netPair.every(net=>row.pins.some(p=>p.net===net))) &&
      pads.every(k=>row.pins.some(p=>p.key===k)));
    if (selected.length) {
      if (selected.some(s=>!rows.includes(s))) throw new Error("指定的步骤与隔离点对不对应，请核对计划。");
      return selected;
    }
    if (!rows.length) throw new Error("当前计划没有符合条件的隔离步骤，不能用其他点对的读数代替。");
    return rows;
  }
  function rowNet(words,scoped=false) {
    const aliases=new Map(Object.entries(board.pairKeys)), names=new Set();
    if (aliases.get("ground")==="GND")
      for (const alias of ["接地","地网","地线"]) aliases.set(alias,"GND");
    for (const m of words.matchAll(new RegExp(data.checkSelection.rowNet,"gi"))) {
      const token=m[0].toLowerCase().replace(/[.]+$/,"");
      if (scoped && !aliases.has(token) && selection.scopeContext.test(token)) continue;
      const after=words.slice(m.index+m[0].length);
      const target=selection.netPrefix.test(words.slice(0,m.index)) &&
        ((/[A-Z]/.test(m[0]) && !/[a-z]/.test(m[0])) || !after.trim());
      if (aliases.has(token) || selection.netSuffix.test(after) || (target && !selection.rowContext.test(token)))
        names.add(aliases.get(token) || null);
    }
    if (names.has(null) || names.size>1)
      throw new Error("无法确定唯一的检查网名，请核对计划或指定步骤编号。");
    return [...names][0];
  }
  // Only an open search can be narrowed. A named pair or step must qualify
  // as stated, regardless of the reading reported against that row.
  function filterKinds(words,rows,broad=false) {
    words=words.replace(new RegExp(data.checkSelection.retest,"gi")," ");
    words=words.replace(new RegExp(data.planQuery.rules.position,"gi")," ");
    const families=new Set(), omitted=new Set();
    for (const m of words.matchAll(new RegExp(locationRules.prefix,"gi"))) {
      const both=new RegExp(locationRules.sharedPrefix,"i").exec(words.slice(0,m.index));
      const negative=locationMatch("noFamily",words.slice(0,both?both.index:m.index)) ||
        locationMatch("familySuffix",words.slice(subjectEnd(m)));
      const group=negative?omitted:families;
      group.add(m.slice(1).join("").toUpperCase());
      if (both) group.add(both[1].toUpperCase());
    }
    if ([...omitted].some(k=>families.has(k)))
      throw new Error("同一组步骤同时被指定和排除，请核对计划范围。");
    const join=selection.joinRows.test(words), isolate=selection.isolation.test(words);
    const include=selection.extras.test(words) || selection.bothFamilies.test(words), exclude=selection.noExtras.test(words);
    const extra=!include && !exclude && (selection.extraOnly.test(words) || selection.extraRows.test(words));
    let regular=exclude || (selection.regular.test(words) && !selection.bothFamilies.test(words));
    if ((join && isolate) || (extra && regular) || selection.kindList.test(words))
      throw new Error("请分别指定各类检查的步骤或点对，避免混用不同的读数。");
    if (!join && !isolate && !extra && !regular && !families.size && !omitted.size) return rows;
    if (broad && isolate && !include && !extra && !families.size && !omitted.size) regular=true;
    const all=broad && !rows.length, net=all?rowNet(words.replace(new RegExp(locationRules.prefix,"gi")," ")):null;
    const supplemental=new Set(board.supplemental);
    const result=(all?board.cards:rows).filter(row=>
      (!families.size || families.has(row.id[0])) && !omitted.has(row.id[0]) &&
      (!net || row.pins.some(p=>p.net===net)) && (!join || row.expected==="closed") && (!isolate || row.expected==="open") &&
      (!regular || !supplemental.has(row.id)) && (!extra || supplemental.has(row.id)));
    if (!broad && rows.length!==result.length)
      throw new Error("指定的步骤或点对与检查种类不符，请核对计划。");
    if (!result.length)
      throw new Error("当前计划没有符合该检查种类的步骤，不能用其他读数代替。");
    return result;
  }
  // Match each requested relation against plan rows. The resolver must be
  // independent of log values, even when called from the log viewer.
  function planQuery(source,original) {
    const cfg=data.planQuery, codePattern=new RegExp(data.selector.guards.CODE,"gi");
    const requireMatch=ok=>{if (!ok) throw new Error(cfg.error);};
    const positional=new RegExp(cfg.rules.position,"i").test(source);
    requireMatch(positional || !new RegExp(cfg.rules.unresolvedFamily,"i").test(source));
    if (new RegExp(data.priorWords+"|"+data.revision,"i").test(source) ||
        selection.reference.test(source) || speech.reference.test(source)) {
      requireMatch(!positional);
      return null;
    }
    const explicit=[...source.matchAll(codePattern)];
    const mixed=["joins","joinsEn","joinsOf","bothEnds","bothEndsEn","owner"];
    if (explicit.length && !["position",...mixed].some(k=>new RegExp(cfg.rules[k],"i").test(source))) return null;
    const words=expanded(source);
    const find=(rule,text=words)=>new RegExp(cfg.rules[rule],"i").exec(text);
    const matches=(rule,text=words)=>[...text.matchAll(new RegExp(cfg.rules[rule],"gi"))];
    const end=m=>m.index+m[0].length;
    const one=list=>{requireMatch(list.length===1);return list[0];};
    const number=raw=>["两","both"].includes(raw.toLowerCase())?"2":numberOf(raw);
    const routes=[...matches("route"),...matches("routeZh")].sort((a,b)=>a.index-b.index);
    const kind=routes.length?null:cfg.selectors.find(k=>find(k));
    if (!routes.length && !kind) return null;
    const m=kind && find(kind);
    let used=m?[m]:routes;
    if (explicit.length && kind!=="position") {
      requireMatch(!mixed.some(k=>find(k,source)));
      return null;
    }
    const pads=board.allPads, rows=board.cards;
    const refOf=k=>k.split(".")[0], numOf=k=>k.split(".")[1];
    const nameOf=k=>board.facts[k].current.net;
    const names=[...new Set(pads.map(nameOf).filter(Boolean))];
    const aliases=new Map(Object.entries(board.pairKeys));
    const owners=[...new Set(pads.map(refOf))];
    const owner=raw=>one(owners.filter(ref=>ref.toLowerCase()===raw.toLowerCase()));
    function net(raw) {
      const key=find("ground",raw)?"ground":raw.toLowerCase();
      const name=aliases.get(key);
      requireMatch(name && !owners.some(ref=>ref.toLowerCase()===key));
      return name;
    }
    function pins(ref,labels) {
      const id=owner(ref);
      return pads.filter(k=>refOf(k)===id && labels.includes(nameOf(k)));
    }
    function family(ref,raw) {
      const stem=raw.toLowerCase();
      const variants=names.filter(n=>n.toLowerCase().startsWith(stem) && "_./-+".includes(n[stem.length]));
      let keys;
      if (variants.length) {
        const suffix=variants.map(n=>find("ending",n.slice(stem.length)));
        requireMatch(!aliases.has(stem) && variants.length===2 && suffix.every(Boolean) && suffix[0][1]===suffix[1][1]);
        requireMatch(["ab","np","hl","+-"].includes(suffix.map(s=>(s[2]||s[3]).toLowerCase()).sort().join("")));
        keys=pins(ref,variants);
        requireMatch(new Set(keys.map(nameOf)).size===2);
      } else {
        requireMatch(find("ground",raw) && aliases.get("ground")==="GND");
        keys=pins(ref,["GND"]);
      }
      requireMatch(keys.length===2);
      return keys.sort((a,b)=>numOf(a).length-numOf(b).length || (a<b?-1:1));
    }
    function direct(a,b) {
      requireMatch(a!==b);
      return one(rows.filter(r=>[a,b].every(k=>r.pins.some(p=>p.key===k))));
    }
    const between=(signal,a,b)=>direct(one(pins(a,[signal])),one(pins(b,[signal])));
    function links(key,ref) {
      const id=owner(ref);
      requireMatch((find("many") || find("count")) && refOf(key)!==id);
      return rows.filter(r=>r.pins.some(p=>p.key===key) && r.pins.some(p=>refOf(p.key)===id));
    }
    function path(joins,start,finish) {
      const edges=new Map();
      for (const r of joins) {
        const [a,b]=r.pins.map(p=>p.key);
        for (const [x,y] of [[a,b],[b,a]]) {
          if (!edges.has(x)) edges.set(x,[]);
          edges.get(x).push([y,r]);
        }
      }
      const parent=new Map([[start,null]]), queue=[start];
      for (const key of queue) for (const [other,row] of edges.get(key)||[]) {
        if (parent.get(key)?.[1]===row) continue;
        requireMatch(!parent.has(other));
        parent.set(other,[key,row]);
        queue.push(other);
      }
      requireMatch(start!==finish && parent.has(finish));
      const result=[];
      while (finish!==start) {
        const [earlier,row]=parent.get(finish);
        result.push(row);
        finish=earlier;
      }
      return result.reverse();
    }

    let result;
    if (routes.length) {
      if (routes.length===1 && ["the","each","both","that","which","what"].includes(routes[0][1].toLowerCase())) return null;
      routes.slice(1).forEach((r,i)=>requireMatch(find("joiner",words.slice(end(routes[i]),r.index))));
      result=routes.map(route=>between(net(route[1]),route[2],route[3]));
    } else if (kind==="position") {
      used=[...matches("position"),...words.matchAll(codePattern)].sort((a,b)=>a.index-b.index);
      result=[];
      for (const [i,item] of used.entries()) {
        if (i) requireMatch(find("joiner",words.slice(end(used[i-1]),item.index)));
        if (selection.editTarget.test(item[0])) {
          const id=stepKey(item[0]);
          requireMatch(!owners.some(r=>r.toUpperCase()===item[0].toUpperCase()) && !aliases.has(item[0].toLowerCase()));
          result.push(one(rows.filter(row=>row.id===id)));
        } else {
          const get=k=>find(k,item[0]), group=get("family"), added=Boolean(get("added"));
          const eligible=rows.filter(r=>group?r.id.startsWith(group[1].toUpperCase()):board.supplemental.includes(r.id)===added);
          const size=get("size"), rank=get("rank");
          requireMatch(size || rank);
          const raw=(size||rank).slice(1).find(Boolean);
          const count=["last","首","末"].includes(raw.toLowerCase())?"1":number(raw), n=Number(count);
          requireMatch(/^[0-9]{1,7}$/.test(count) && n>0 && n<=eligible.length);
          if (size) result=result.concat(get("tail")?eligible.slice(-n):eligible.slice(0,n));
          else result.push(eligible[get("tail")?eligible.length-n:n-1]);
        }
      }
    } else if (["bothEnds","bothEndsEn"].includes(kind)) {
      const num=number(m[1]);
      result=[one(rows.filter(r=>board.supplemental.includes(r.id) && r.pins.every(p=>numOf(p.key)===num)))];
    } else if (kind==="numbered") {
      const left=owner(m[1]), right=owner(m[2]);
      result=matches("numberPair",m[3]).map(pair=>{
        requireMatch(pair[1]===pair[2]);
        return direct(left+"."+pair[1],right+"."+pair[2]);
      });
    } else if (kind==="equalFamily") {
      const a=family(m[2],m[1]), b=family(m[3],m[1]);
      requireMatch(a.every((k,i)=>numOf(k)===numOf(b[i])));
      result=a.map((k,i)=>direct(k,b[i]));
    } else if (kind==="grouped") {
      const key=findKey(m[1],pads);
      result=[m[3],m[4]].map(n=>direct(key,owner(m[2])+"."+number(n)));
    } else if (kind==="toFamily") {
      const key=findKey(m[1],pads);
      result=family(m[3],m[2]).map(other=>direct(key,other));
    } else if (kind==="across") {
      const key=findKey(m[3],pads), other=[owner(m[1]),owner(m[2])].filter(ref=>ref!==refOf(key));
      result=links(key,one(other));
    } else if (kind==="toPads") {
      result=links(findKey(m[1],pads),m[2]);
    } else if (kind==="twoPins") {
      result=[direct(...family(m[1],m[2]))];
    } else if (kind==="channel" || kind==="isolate") {
      let ref, first, second;
      if (kind==="channel") {
        ref=owner(m[1]);
        first=net(cfg.channels[m[3]]+"_"+m[2]);
        second=net(m[4]);
      } else {
        const place=find("place");
        if (place) {used.push(place);ref=owner(place[1]);}
        first=net(m[1]);second=net(m[2]);
      }
      requireMatch(first!==second);
      result=rows.filter(r=>r.expected==="open" && [first,second].every(n=>r.pins.some(p=>p.net===n)));
      if (!selection.extras.test(words)) {
        const extra=selection.extraOnly.test(words) || !!find("extra"), supplemental=new Set(board.supplemental);
        requireMatch(!extra || !selection.regular.test(words));
        result=result.filter(r=>supplemental.has(r.id)===extra);
      }
      if (ref) {
        const which=kind==="channel" || find("internal")?"every":"some";
        result=result.filter(r=>r.pins[which](p=>refOf(p.key)===ref));
      }
    } else if (kind==="fan" || kind==="fanEn") {
      const signal=one(matches("token").filter(t=>aliases.has(t[0].toLowerCase()) &&
        !(m.index<=t.index && t.index<end(m))));
      used.push(signal);
      result=[m[2],m[3]].map(ref=>between(net(signal[0]),m[1],ref));
    } else {
      const signal=net(kind==="owner"?m[2]:m[1]);
      result=rows.filter(r=>r.expected==="closed" && r.pins.every(p=>p.net===signal));
      const span=find("span");
      if (kind==="owner") {
        const key=one(pins(m[1],[signal]));
        result=result.filter(r=>r.pins.some(p=>p.key===key));
      } else if (span) {
        used.push(span);
        const [start,finish]=[span[1],span[2]].map(ref=>one(pins(ref,[signal])));
        result=find("sequence")?path(result,start,finish):[direct(start,finish)];
      }
    }
    let rest=words;
    const clear=m=>{rest=rest.slice(0,m.index)+" ".repeat(m[0].length)+rest.slice(end(m));};
    used.forEach(clear);
    requireMatch(!find("unresolvedFamily",rest) && !find("position",rest));
    for (const count of matches("count")) {
      if (kind==="position" && used.some(m=>m.index<=count.index && count.index<end(m))) continue;
      requireMatch(number(count[1]||count[2])===String(result.length));
      clear(count);
    }
    requireMatch(!new RegExp(cfg.rules.outside).test(rest) && !find("alternative",rest));
    requireMatch(!find("unresolved",rest) && !(result.length>1 && find("singular")));
    requireMatch(!matches("token",rest).some(t=>aliases.has(t[0].toLowerCase())));
    requireMatch(!find("unboundLeft",words.slice(0,Math.min(...used.map(item=>item.index)))) &&
      !find("unboundRight",words.slice(Math.max(...used.map(end)))));
    requireMatch(result.length && result.length===new Set(result.map(row=>row.id)).size);
    for (const omit of original.normalize("NFKC").matchAll(new RegExp(data.omit,"gi"))) {
      const step=new RegExp(data.selector.guards.CODE,"i").exec(omit[0]);
      const pad=new RegExp(data.pad,"i").exec(omit[0]);
      if (step) {
        const id=step[0][0].toUpperCase()+step[0].slice(1).replace(/[ #]/g,"").padStart(3,"0");
        requireMatch(!result.some(row=>row.id===id));
      }
      requireMatch(!pad || !result.some(r=>r.pins.some(p=>p.key.toLowerCase()===pad[1].toLowerCase())));
    }
    return result;
  }
  function scopedRows(words,pads,selected) {
    const pins=[...words.matchAll(new RegExp(data.pad,"gi"))], bound=new Set(), free=new Set();
    const bank=new Map(selected.map(s=>[s.id,s]));
    let start=0;
    for (const [i,pin] of pins.entries()) {
      const end=pin.index+pin[0].length;
      if (i+1<pins.length && speech.padJoin.test(words.slice(end,pins[i+1].index))) continue;
      const prefix=words.slice(0,pins[start].index);
      const before=new RegExp("("+data.selector.guards.CODE+")"+data.checkSelection.label,"i").exec(prefix);
      const after=new RegExp(data.stepAfter,"i").exec(words.slice(end));
      const keys=pins.slice(start,i+1).map(m=>findKey(m[1],board.allPads));
      for (const label of [before,after]) if (label) {
        const id=label[1][0].toUpperCase()+label[1].slice(1).replace(/[ #]/g,"").padStart(3,"0");
        if (!keys.every(k=>bank.get(id)?.pins.some(p=>p.key===k)))
          throw new Error("标注的焊盘与相邻步骤不对应，请逐条核对。");
      }
      for (const key of keys) (before || after ? bound : free).add(key);
      start=i+1;
    }
    const required=pads.filter(k=>!bound.has(k) || free.has(k));
    if (required.length && (required.length<=2 || subjectRules.stepScope.test(words) || subjectRules.padFilter.test(words))) {
      selected=selected.filter(s=>required.every(k=>s.pins.some(p=>p.key===k)));
      if (!selected.length) throw new Error("指定步骤范围内没有同时符合焊盘条件的点对，请核对编号和脚号。");
      if (selected.length!==bank.size && selection.common.test(words))
        throw new Error("指定焊盘不是这些步骤的公共触点，请核对编号和脚号。");
    }
    return selected;
  }
  function related(text) {
    const raw=references(text,true), omitted=[];
    const scope=raw.replace(new RegExp(data.checkSelection.exclude,"gi"),(match,left,right,index)=>{
      if (selection.moreExcluded.test(raw.slice(index+match.length)) || selection.negative.test(raw.slice(0,index)))
        throw new Error("排除范围不明确，请逐个写出要排除的完整步骤编号。");
      omitted.push(...(left||right).match(new RegExp(data.selector.guards.CODE,"gi")));
      return " ";
    });
    const checked=scope.replace(new RegExp(locationRules.prefix,"gi"),"family").replace(selection.stateTail," ");
    if (selection.badExclude.test(checked))
      throw new Error("排除条件缺少完整的步骤编号，请核对范围。");
    if (!omitted.length) return relatedInScope(text);
    let rows=relatedInScope(scope,text);
    const omittedText=model.normalize(omitted.join(", "));
    const excluded=new Set(rowNumbers(omittedText,[],omittedText));
    if (!rows.length) {
      if (!selection.collection.test(scope)) throw new Error("请写明排除步骤后要核对的记录范围。");
      rows=board.cards;
    }
    if ([...excluded].some(row=>!rows.includes(row)))
      throw new Error("要排除的步骤不在指定范围内，请核对计划和编号。");
    const kept=rows.filter(row=>!excluded.has(row));
    if (!kept.length) throw new Error("排除后没有可核对的步骤，请确认范围。");
    return kept;
  }
  const locationRules=data.planQuery.scope.rules;
  const locationMatch=(k,words)=>new RegExp(locationRules[k],"i").test(words);
  function rowSubject(words) {
    words=words.replace(new RegExp(locationRules.expectedChoice,"gi")," ");
    if (locationMatch("consistency",words)) words=words.replace(new RegExp(locationRules.observations,"gi")," ");
    return words;
  }
  // Match locations independently of electrical state. A one-ended scope is
  // inclusive of checks with both tips there unless a cross-header rule applies.
  function locationRows(words,original) {
    const cfg=data.planQuery.scope;
    if (!locationMatch("collection",words) || locationMatch("implicitPin",words)) return null;
    const rules=[...cfg.pairs,...cfg.local,...cfg.touch,"inside","across","numbers","avoid"];
    const stripSteps=text=>text.replace(new RegExp(data.selector.guards.CODE,"gi")," ");
    if (!rules.some(k=>locationMatch(k,stripSteps(words)))) return null;
    if (locationMatch("pair",words) && new RegExp(data.planQuery.rules.sequence,"i").test(words)) return null;
    if (selection.reference.test(words) || speech.reference.test(words)) return null;
    const requireScope=ok=>{if (!ok) throw new Error(cfg.error);};
    const getRef=key=>key.split(".")[0];
    const owners=[...new Set(board.allPads.map(getRef))], aliases=new Map(Object.entries(board.pairKeys));
    const routes=[...expanded(words).matchAll(new RegExp(data.planQuery.rules.route,"gi"))];
    if (routes.length>1 || routes.some(m=>aliases.has(m[1].toLowerCase()))) return null;
    function owner(token) {
      const matches=owners.filter(ref=>ref.toLowerCase()===token.toLowerCase());
      requireScope(matches.length===1 && !aliases.has(token.toLowerCase()) && !isStep.test(token.toLowerCase()));
      return matches[0];
    }
    const refs=new Set(), relations=new Set(), numbers=new Set(), avoid=new Set();
    let rest=expanded(words);
    for (const rule of rules) {
      rest=rest.replace(new RegExp(locationRules[rule],"gi"),(match,...args)=>{
        const index=args[args.length-2], start=rest.slice(0,index);
        const neg=locationMatch("negative",start) || locationMatch("opposite",rest.slice(index+match.length));
        if (rule==="avoid") {
          requireScope(!neg);
          avoid.add(findKey(args[0],board.allPads));
        } else if (rule==="numbers") {
          requireScope(!neg && !numbers.size);
          const labels=args[0].match(/[0-9]+/g);
          for (const n of labels) numbers.add(n);
          requireScope(labels.length===numbers.size);
        } else if (rule==="inside" || rule==="across") {
          relations.add((rule==="inside")!==neg?"inside":"across");
          if (neg) return " exclude ";
        } else {
          requireScope(!neg);
          const names=args.slice(0,-2).filter(Boolean).map(owner);
          if (cfg.pairs.includes(rule)) {
            requireScope(new Set(names).size===2);
            relations.add("across");
          } else if (cfg.local.includes(rule) && !locationMatch("include",start)) relations.add("inside");
          for (const name of names) refs.add(name);
        }
        return " ";
      });
    }
    if (!refs.size && !relations.size && !numbers.size && !avoid.size) return null;
    requireScope(relations.size<=1 && (refs.size<=1 || (refs.size===2 && relations.has("across"))));
    if (refs.size) rest=rest.replace(new RegExp(locationRules.at,"gi"),(match,a,b,index)=>{
      requireScope(!locationMatch("negative",rest.slice(0,index)) && refs.has(owner(a||b)));
      return " ";
    });
    const hasPad=new RegExp(data.pad,"i").test(rest), hasStep=new RegExp(data.selector.guards.CODE,"i").test(rest);
    if (hasPad || hasStep) requireScope((refs.size || relations.size || avoid.size) && !(hasPad && hasStep));
    requireScope(!new RegExp(data.priorWords,"i").test(words));
    for (const m of words.matchAll(new RegExp(data.revision,"gi"))) {
      if (new RegExp("^"+data.revArticle).test(words.slice(m.index))) continue;
      const tag=m.slice(1).join("").toLowerCase();
      const matches=name=>name && [name,name.split("-").pop()].some(s=>s.toLowerCase()===tag);
      requireScope(matches(board.current) && !matches(board.old));
    }
    rest=rest.replace(new RegExp(data.revision,"gi")," ");
    if (board.current) {
      const escaped=board.current.replace(/[.*+?^$()|[\]{}\\]/g,"\\$&");
      rest=rest.replace(new RegExp("(?<![a-z0-9_-])"+escaped+"(?![a-z0-9_-])","gi")," ");
    }
    rest=rest.replace(new RegExp("\\bexclude *"+locationRules.andKind,"gi")," exclude ");
    const join=locationMatch("notIsolate",rest);
    rest=rest.replace(new RegExp(locationRules.notIsolate,"gi")," ");
    const isolate=locationMatch("notJoin",rest);
    rest=rest.replace(new RegExp(locationRules.notJoin,"gi")," ");
    if (isolate) rest+=" 隔离检查";
    if (join || locationMatch("join",rest)) rest+=" 同网检查";
    const pads=new Set([...rest.matchAll(new RegExp(data.pad,"gi"))].map(m=>findKey(m[1],board.allPads)));
    requireScope(pads.size<=1 && ![...pads].some(p=>avoid.has(p)));
    rest=rest.replace(new RegExp(data.pad,"gi")," ");
    const explicit=rowNumbers(model.normalize(rest),[],original);
    let remaining=stripSteps(rest);
    const net=rowNet(remaining,true);
    for (const m of remaining.matchAll(new RegExp(locationRules.named,"gi")))
      requireScope(aliases.has(m[1].toLowerCase()) || locationMatch("context",m[1]));
    remaining=remaining.replace(new RegExp(data.checkSelection.rowNet,"gi"),(token,index)=>{
      if (!aliases.has(token.toLowerCase().replace(/[.]+$/,""))) return token;
      requireScope(!locationMatch("negatedName",remaining.slice(0,index)));
      return " ";
    });
    const counts=[];
    remaining=remaining.replace(new RegExp(data.planQuery.rules.count,"gi"),(match,n,both)=>{
      const raw=n||both;
      counts.push(["两","both"].includes(raw.toLowerCase())?"2":numberOf(raw));
      return " ";
    });
    for (const key of ["eitherValue","bothUnread"])
      remaining=remaining.replace(new RegExp(data.planQuery.readings[key],"gi")," ");
    requireScope(!locationMatch("remaining",remaining) && !locationMatch("alternative",remaining));
    for (const m of remaining.matchAll(new RegExp(locationRules.uppercase,"g")))
      requireScope(aliases.has(m[0].toLowerCase()) || ["ID","IDs"].includes(m[0]));
    if (numbers.size) for (const ref of refs.size?refs:[null]) {
      const labels=new Set(board.allPads.filter(k=>!ref || getRef(k)===ref).map(k=>k.split(".")[1]));
      requireScope([...numbers].every(n=>labels.has(n)));
    }
    const rows=(explicit.length?explicit:board.cards).filter(row=>{
      const keys=row.pins.map(p=>p.key), ports=new Set(keys.map(getRef));
      return [...refs].every(r=>ports.has(r)) && [...pads].every(p=>keys.includes(p)) &&
        !keys.some(k=>avoid.has(k)) && (!net || row.pins.some(p=>p.net===net)) && (!relations.has("inside") || ports.size===1) &&
        (!relations.has("across") || ports.size===2) && (!numbers.size || keys.every(k=>numbers.has(k.split(".")[1])));
    });
    requireScope(rows.length);
    if (explicit.length && rows.length!==explicit.length)
      requireScope((subjectRules.stepScope.test(words) || subjectRules.padFilter.test(words)) && !selection.common.test(words));
    const result=filterKinds(rest,rows,!explicit.length);
    requireScope((result.length===1 || !locationMatch("singular",words)) && counts.every(n=>n===String(result.length)));
    return result;
  }
  function relatedInScope(text,original=text) {
    const scope=rowSubject(references(text));
    const scoped=locationRows(scope,original);
    if (scoped) return scoped;
    const subject=selection.joinRows.test(scope)?
      scope.replace(new RegExp(data.selector.guards.CODE,"gi"),"($&)"):scope;
    const planned=planQuery(subject,original);
    if (planned) return filterKinds(scope,planned);
    const source=expandPadNames(scope,board.allPads);
    const part=model.normalize(source), words=expanded(source);
    let mates=[];
    const pads=namedPads(text,false,true,mates);
    let selected=rowNumbers(part,pads,original);
    if (selected.length && pads.length) selected=scopedRows(words,pads,selected);
    const isolation=selection.isolation.test(words);
    const netPair=isolation?namedPair(text):null;
    if (isolation && !netPair && pairIssue(text))
      throw new Error("指定网名不能确定唯一隔离点对，请核对计划。");
    const auditAny=!selection.choose.test(words) && (
      (selection.each.test(words) && selection.recorded.test(words)) ||
      ((selection.query.test(words) || speech.auditAny.test(words)) &&
       (selection.state.test(words) || speech.auditState.test(words))));
    if (selected.length>1 && speech.orElse.test(words) && !auditAny)
      throw new Error("有多个备选步骤，请指定要核对的步骤。");
    let wanted=checkOwners(words,pads,selected,netPair);
    const groups=[...words.matchAll(new RegExp(data.padPair,"gi"))];
    if (!mates.length) mates=distributed(words,pads);
    if (mates.length) {
      const paired=plannedPairs(mates,pads);
      if (wanted.length && (paired.length!==wanted.length || paired.some(s=>!wanted.includes(s))))
        throw new Error("指定点对与参照步骤不一致，请逐对核对。");
      wanted=paired;
    }
    const searchIsolation=isolation && !wanted.length && pads.length<=2;
    if (searchIsolation) wanted=isolationRows(words,pads,selected,netPair);
    if (selected.length) {
      const byLabel=raw=>{
        const id=raw[0].toUpperCase()+raw.slice(1).replace(/[ #]/g,"").padStart(3,"0");
        return selected.find(s=>s.id===id);
      };
      for (const note of words.matchAll(new RegExp(data.stepNote,"gi"))) {
        const s=byLabel(note[1]);
        if (s && namedPads(note[2],false,true,[],true).some(k=>!s.pins.some(p=>p.key===k)))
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
      if (wanted.length && (wanted.length!==selected.length || selected.some(s=>!wanted.includes(s))))
        throw new Error("指定步骤与要求核对的点对不一致。");
      return filterKinds(words,selected);
    }
    if (wanted.length) return filterKinds(words,wanted,searchIsolation && pads.length<2);
    if (!pads.length) return filterKinds(words,[],true);
    if (pads.length>2 || groups.length>1) {
      const sep=new RegExp("^"+data.pairSeparator+"$","i");
      const num=(words.match(new RegExp(data.pad,"gi"))||[]).length;
      if (groups.length<2 || 2*groups.length!==num || groups.some((g,i)=>i &&
          !sep.test(words.slice(groups[i-1].index+groups[i-1][0].length,g.index))))
        throw new Error("每组请明确写出一对焊盘，用逗号分隔，或直接列出步骤编号。");
      return filterKinds(words,plannedPairs(groups.map(g=>g.slice(1).map(p=>findKey(p,board.allPads))),pads));
    }
    const cards = board.cards.filter(s=>pads.every(k=>s.pins.some(p=>p.key===k)));
    if (cards.length===1 || (pads.length===1 && cards.length)) return filterKinds(words,cards,pads.length===1);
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
  // Keep addresses after a filter edit unless a replacement log request
  // names its own steps or explicitly resets the scope to the whole sheet.
  function logRevision(word,addressing) {
    const opt=data.planQuery.readings;
    word=word.replace(new RegExp(opt.blankTail),"未填");
    const source=word.normalize("NFKC").replace(/’/g,"'");
    const cue=new RegExp(opt.logCue,"i");
    for (const cut of [...source.matchAll(new RegExp(opt.withdraw,"gi"))].reverse()) {
      const after=source.slice(cut.index+cut[0].length).trim();
      if (new RegExp(opt.wholeLog,"i").test(after) && !new RegExp(opt.sameScope,"i").test(after) &&
          cue.test(after)) return after;
      if (!cue.test(source.slice(0,cut.index))) continue;
      const target=new RegExp(data.selector.guards.CODE,"i").exec(after);
      if (!addressing) {
        if (target && !cue.test(after) && !new RegExp(opt.filterOnly,"i").test(cut[0])) continue;
        return after;
      }
      if (target && !selection.omit.test(after.slice(0,target.index)) && cue.test(after) &&
          new RegExp(opt.newAsk,"i").test(after)) return after;
    }
    return word;
  }
  function logSelection(word) {
    word=logRevision(word,true);
    const normalized=model.normalize(word);
    const start=new RegExp(data.logScope).exec(normalized);
    if (start && start.index && normalized.length===word.length &&
        /[^ .,?!。？！]/.test(normalized.slice(start.index+start[0].length)) &&
        !new RegExp(data.localRecord).test(normalized.slice(0,start.index))) word=word.slice(start.index);
    const rows=related(word);
    if (!board.topics.log) return {rows};
    word=logRevision(word,false);
    const raw=references(word,true);
    const kept=raw.replace(new RegExp(data.checkSelection.exclude,"gi")," ");
    let input=(kept===raw ? references(word) : kept).toLowerCase();
    const opt=data.planQuery.readings;
    input=input.split(new RegExp(opt.revise)).pop().replace(new RegExp(opt.quotes,"g"),"")
      .replace(new RegExp(opt.skipToken,"g"),"$1跳过");
    if (new RegExp(opt.summary).test(input)) {
      const parts=input.split(new RegExp(opt.listOnly));
      if (parts.length===1) return {rows};
      input=parts.pop();
    }
    if (new RegExp(opt.replay).test(input) || locationMatch("consistency",input)) return {rows};
    if (new RegExp(opt.perRow).test(input))
      input=input.replace(new RegExp(opt.annotation,"g")," ");
    for (const key of ["statusChoice","concession","skipNote","distinguish"])
      input=input.replace(new RegExp(opt[key],"g")," ");
    input=input.replace(new RegExp(opt.offList,"g"),"omit $1")
      .replace(new RegExp(opt.omitPair,"g"),"omit $1 and omit $2");
    for (const [lang,verb] of [["En","omit "],["Zh","排除"]]) {
      const labels=new RegExp(opt["states"+lang],"g");
      input=input.replace(new RegExp(opt["omit"+lang],"g"),(_,list)=>
        list.match(labels).map(state=>verb+state).join(" "));
    }
    input=input.replace(new RegExp(opt.noValue,"g"),"no reading").replace(new RegExp(opt.nothingWritten,"g"),"留空")
      .replace(new RegExp(data.logJudgement,"g")," ");
    const modifiers=new Set(), targets=new Set();
    const ask=new RegExp(data.logAsk).test(input);
    if (ask) {
      for (const value of ["Open","Closed"]) {
        const state=value.toLowerCase();
        input=input.replace(new RegExp(opt["expected"+value],"g"),()=>{targets.add(state);return " ";});
        if (new RegExp(opt["confirms"+value]).test(input)) modifiers.add(state).add("match");
      }
      input=input.replace(new RegExp(opt.noContinuity,"g"),"measured open");
      for (const [name,pattern] of Object.entries(data.logModifiers))
        input=input.replace(new RegExp(pattern,"g"),()=>{modifiers.add(name);return " ";});
      input=input.replace(new RegExp(opt.includePair,"g")," ");
      input=input.replace(new RegExp(opt.pairedStates,"g"),()=>{modifiers.add("unmeasured");return " ";});
    }
    const includeSkip=new RegExp(opt.includeSkip).test(input);
    input=input.replace(new RegExp(opt.includeSkip,"g")," ");
    const includeBlank=new RegExp(opt.includeBlank).test(input);
    input=input.replace(new RegExp(opt.includeBlank,"g")," ");
    const alternatives=input.replace(new RegExp(opt.eitherValue,"g"),"value");
    const unrestricted=new RegExp(opt.eitherAllowed).test(input);
    const kinds=new Set(Object.entries(data.logLists).filter(([name,p])=>
      ["open","closed","unmeasured"].includes(name)?
        (ask && (name==="unmeasured" || !unrestricted) && new RegExp(p).test(alternatives)):
        new RegExp(p).test(input)).map(([name])=>name));
    if ((kinds.has("skip") && kinds.has("pending") && new RegExp(opt.splitUnread).test(input)) ||
        (kinds.has("pending") && includeSkip) || (kinds.has("skip") && includeBlank)) {
      kinds.delete("skip"); kinds.delete("pending"); kinds.add("unmeasured");
    }
    if (modifiers.size===1 && modifiers.has("notSkipped") && !kinds.size &&
        new RegExp(data.logMissing).test(input)) kinds.add("pending");
    const states=new Set([...modifiers,...kinds]);
    const observed=["open","closed"].filter(k=>states.has(k));
    if (targets.size===1 && observed.length===1)
      states.add(targets.has(observed[0])?"match":"mismatch");
    else if (targets.size===1 && !observed.length && states.has("match")!==states.has("mismatch"))
      states.add(targets.has("open")===states.has("match")?"open":"closed");
    const requests=[...states].map(k=>data.logAccepts[k]);
    if (!requests.length || (requests.length>1 && new RegExp(data.logEither).test(alternatives))) return {rows};
    const allowed=requests[0].filter(s=>requests.every(states=>states.includes(s)));
    if (!allowed.length && new RegExp(opt.requireBoth).test(input)) throw new Error(opt.ambiguous);
    const kind=Object.keys(data.logAccepts).find(k=>data.logAccepts[k].length===allowed.length &&
      data.logAccepts[k].every(s=>allowed.includes(s)));
    if (!kind) return {rows};
    const selected=(rows.length ? rows : board.cards).filter(item=>{
      const state=item.result;
      return allowed.includes(["match","mismatch"].includes(state)?
        item.recorded+state[0].toUpperCase()+state.slice(1):state);
    });
    const where=rows.length ? "指定的 "+rows.length+" 步中" : "整份记录中";
    return {rows:selected,within:rows.map(r=>r.id),note:where+data.logLabels[kind]+"的有 "+selected.length+" 步。"};
  }
  function renderTopic(t,selected=null) {
    const {probes,coverage:s,log:r} = board.topics;
    const head = byId("headline");
    if (t === "changes") {
      const changes=selected===null?board.topics.changes:board.topics.changes.filter(item=>selected.has(item.key));
      head.textContent = selected===null ? (changes.length ? "接口有 "+changes.length+" 项差异" : "比较范围内没有发现变化") :
        !selected.size ? "限定范围内没有符合筛选条件的焊盘" :
        changes.length ? "所选 "+selected.size+" 个焊盘有 "+changes.length+" 项差异" : "所选焊盘没有发现变化";
      add(answer, "p", board.old+" → "+board.current+"　·　"+(selected===null?"":"完整比较 ")+board.status,"intro");
      if (selected!==null) button(answer,"查看完整比较",()=>run("changes"),"quiet");
      const pin = p=>p?(p.net||"未分配"):"无此焊盘";
      for(const item of changes) {
        const box = add(answer, "div", null, "line");
        add(box,"strong",item.key+"　"+data.kinds[item.kind]+"　"+pin(item.old)+" → "+pin(item.new),"mono");
        if (item.partner && (selected===null || selected.has(item.partner))) add(box,"p","互换脚 "+item.partner,"quiet");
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
      let selectedChanges=null;
      let route=null, rows=[], direct=null, pins=explicitPin?[explicitPin]:[], logNote="", within=[], candidateNote="";
      // A full-input restriction has priority over pin shortcuts and
      // topic buttons while the same question is still in the input.
      if (q.trim() && model.restriction(model.attributes(model.normalize(model.validate(q))))) {
        route=model.classify(q); topic=route.choice;
        pins=[]; manual="";
        for (const b of choices) b.setAttribute("aria-pressed","false");
        for (const id of ["pairNote","designNote"]) byId(id).replaceChildren();
      }
      if (!topic) {
        const word=model.validate(q);
        const literal=word.normalize("NFKC").replace(/’/g,"'"),normalized=spoken(literal);
        const named=expandPadNames(literal,Object.keys(board.facts),true);
        if (named!==literal) {
          pins=named.split("/");topic="pin";
        } else if (isPadList.test(literal)) {
          const pool=Object.keys(board.facts);
          pins=[...new Set(literal.match(new RegExp(data.pad,"gi")).map(k=>findKey(k,pool)))];
          topic="pin";
        } else if (isPin.test(normalized)) {
          pins=[findKey(normalized, Object.keys(board.facts))];topic="pin";
        } else if (aliases.some(re=>re.test(normalized)) || standaloneContacts(normalizeContactList(normalized,false))) {
          pins=namedPads(word,true);topic="pin";
        } else if (namedNet.some(re=>re.test(normalized)) && (pins=namedPads(word,false,true)).length) {
          topic="pin";
        } else if (isStep.test(model.normalize(word))) topic="step";
        else {
          if ([...word].length < 2) throw new Error("请用简短问题说明想查询的内容。");
          route=model.classify(q); topic=route.choice;
        }
        if (topic==="probes") direct=unplannedDesign(word);
        if (topic==="log") ({rows,note:logNote,within=[]}=logSelection(word));
        else if (!direct && ["step","probes"].includes(topic)) rows=related(word);
        if (topic==="changes" || topic==="coverage") {
          try {
            if (topic==="changes") {
              const scoped=changePads(word);
              if (scoped!==null) selectedChanges=new Set(scoped);
              pins=scoped||[];
            } else pins=namedPads(word,false,true);
          }
          catch (e) {
            if (topic!=="changes" || !(e instanceof DirectionRequest)) throw e;
            pins=pairedLabels(word);
            if (!pins.length) throw e;
            selectedChanges=new Set(pins);
            candidateNote=data.directionLimit;
          }
        }
      }
      explain(route,topic);
      byId("topic").textContent = manual ? "直接查看 · "+data.label[topic] : data.label[topic];
      if (direct) {
        byId("headline").textContent=direct.join(" ↔ ")+" · 仅核对设计";
        add(answer,"p",data.noDirect,"intro");
        const lines=compareDesign(answer,direct);
        lines.push(...locator(direct,false));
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
        if (["powered","assembled"].includes(route.reason)) {
          byId("safety").textContent=data.limit;
          add(answer,"p","当前问句描述的状态不符合裸板检查条件。按主题查看也会保留这项限制。","line quiet");
        }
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
      if (logNote) add(answer,"p",logNote,"intro");
      if (candidateNote) add(answer,"p",candidateNote,"warn");
      for (const pin of pins) pinBox(pin);
      if (topic==="pin") byId("headline").textContent=pins.join("、")+" · 网名和计划";
      else if (rows.length) stepAnswer(rows,topic);
      else if (logNote) {
        byId("headline").textContent="没有符合条件的记录";
        if (within.length) add(answer,"p","筛选范围　"+within.join("、"),"line");
        add(answer,"p","只核对这次筛选。结果为零不能证明其他步骤合格。","quiet");
      }
      else renderTopic(topic,selectedChanges);
      if (topic !== "coverage") byId("safety").textContent=data.limit;
      const lines=[];
      if (logNote) {
        lines.push(logNote);
        if (within.length) lines.push("筛选范围　"+within.join("、"));
      }
      if (candidateNote) lines.push(candidateNote);
      if (selectedChanges!==null) lines.push(board.old+" → "+board.current,byId("headline").textContent);
      else if (!logNote && board.texts[topic]) lines.push("--topic "+topic,board.texts[topic]);
      if (topic==="coverage") lines.push(board.scopeText,...board.workText);
      if (pairNote) lines.push("--net-pair "+pair.join(" "),pairNote);
      if (warning) lines.push(warning);
      for (const key of pins) lines.push("--pin "+key,board.pointTexts[key],board.visitTexts[key]);
      for (const row of rows) lines.push("--step "+row.id,board.stepTexts[row.id]);
      const targets=[...pins,...rows.flatMap(r=>r.pins.map(p=>p.key))];
      if (targets.length) {
        const show=topic==="pin" || /坐标|平移|位移|偏移|挪了|毫米|\b(?:xy|coordinates?|displacement|mm|millimet(?:er|re)s?)\b/i.test(q);
        lines.push(...locator(targets,show));
      }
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
      if (e instanceof DirectionRequest && e.options && e.options.length) {
        add(answer,"p","只按当前图纸网名查脚，不推断收发方向。确认网名后可单独查看。","intro");
        const links=add(answer,"div",null,"actions");
        for (const [label,key] of e.options)
          button(links,label+" · "+key,()=>{input.value=key;run("pin",key);},"tiny");
      }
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
