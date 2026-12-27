/* The same fitted coefficients as pinwitness.intent. No network, storage or evaluation of input. */
function makeSelector(spec) {
  "use strict";
  const {labels, scale, samples, features, weights, guards} = spec;
  const han = /[\u3400-\u9fff]/;
  const matches = (values, names) => names.some(k => values.has(k));
  const esc = word => word.replace(/[.*+?^$()|[\]\\]/g, "\\$&");
  const stop = new Set(spec.stop);
  const focusOn = new RegExp(spec.focus.map(esc).join("|"));
  const rules = new Map(spec.terms.map(([key, entries]) => [key,
    new RegExp(entries.split("|").map(w =>
      w[0] > "z" ? esc(w) : "(?<![a-z])" + esc(w) + "(?![a-z])"
    ).join("|"))
  ]));
  const pattern = Object.fromEntries(Object.entries(guards).map(([k, v]) =>
    [k, new RegExp(v, ["OFF","NO_PARTS","UNLINKED","CLEARED","NOT_MOUNTED"].includes(k) ? "g" : "")]));
  const roles = Object.entries(spec.roles).map(([key, re]) => [key, new RegExp(re)]);
  const address = new RegExp(spec.roles.address);
  const frames = spec.frames.map(rule=>({...rule,expr:new RegExp(rule.expr)}));
  function normalize(q) {
    return q.normalize("NFKC").toLowerCase().replace(/’/g, "'");
  }
  function validate(raw) {
    if (typeof raw !== "string" || !raw.trim() || /[\p{Z}\p{C}]/u.test(raw.replace(/ /g, "")) ||
        new TextEncoder().encode(raw).length > 512) throw new Error("请使用一行非空的简短问题，上限 512 字节");
    return raw.trim();
  }
  function focus(question) {
    let text = normalize(question);
    if (pattern.CONDITION_NOTE.test(text)) {
      const parts=text.split(/[。;；,，]|[.](?=\s)/);
      const last=parts.pop(), context=parts.join(" ");
      if (context && pattern.CODE.test(last) && !pattern.CODE.test(context) &&
          !address.test(context) && !pattern.NOTE_REQUEST.test(context))
        text=last;
    }
    text = text.replace(pattern.NO_PARTS, " ").replace(pattern.OFF, " ").trim() || text;
    text = text.split(focusOn).pop().trim() || text;
    const keep = text.split(/[，。;；,?!？！]+|[.](?=\s)/)
      .filter(x => x.trim() && !spec.ignore.some(w => x.trim().startsWith(w)));
    return keep.join(" ").trim() || text;
  }
  function powered(text) {
    text=text.replace(pattern.CLEARED," ");
    return pattern.ENERGY.test(text) || rules.get("live").test(text.replace(pattern.OFF, " "));
  }
  function concepts(text) {
    const found = new Set();
    for (const [key, re] of rules) if (key !== "live" && re.test(text)) found.add(key);
    if (powered(text)) found.add("live");
    if (pattern.CODE.test(text) && pattern.OUTCOME.test(text) && !pattern.EXPECTED.test(text)) {
      found.add("record"); found.add("observed");
    }
    if (pattern.EXPECTED.test(text) && !pattern.OBSERVATION.test(text) &&
        (pattern.FUTURE.test(text) || !matches(found, ["observed", "fault", "remaining", "progress"]))) {
      for (const key of ["record", "observed", "discrepancy"]) found.delete(key);
      found.add("expect");
    }
    if (found.has("remaining") && !matches(found, ["physical", "tip", "point", "contact", "reference", "continuity"])) {
      for (const key of ["place", "position", "verification"]) found.delete(key);
    }
    if (pattern.UNIT.test(text)) found.add("units");
    for (const [key, re] of roles) if (re.test(text)) found.add(key);
    const context = new Set(found);
    const include=(...keys)=>keys.forEach(k=>found.add(k));
    const discard=(...keys)=>keys.forEach(k=>found.delete(k));
    if (context.has("lineage")) {
      include("versions");
      if (!matches(context,["registered","reportedState","fault","physical","setup"]))
        discard("observed","record","progress");
    }
    if ((context.has("accessRule") || context.has("assignmentUse")) &&
        !matches(context,["reportedState","registered","instrument","provenance","setup","contactTest"])) {
      include("inventory","scope","schedule");
      if (context.has("accessRule") && !context.has("job")) {
        include("access");
        if (context.has("address") && !matches(context,["record","instrument","fault"]))
          discard("cause");
      }
    }
    if (context.has("contactTest") && !matches(context,["reportedState","registered"]))
      include("setup","place","expect");
    if (context.has("reportedState")) include("registered","record","observed");
    if (["versions","harness","retain"].every(k=>context.has(k)) && !context.has("registered"))
      include("compare","baseline","assignment");
    if (["precheck","registered","retest","conclusion"].every(k=>found.has(k)) &&
        !rules.get("conclusion").test(text.replace(new RegExp(spec.roles.precheck,"g"),""))) {
      found.delete("conclusion");
    }
    if (found.has("versions") && !matches(found,["registered","setup","target","physical"]) &&
        (!found.has("continuity") || found.has("swap"))) {
      found.add("revision"); found.add("compare");
    }
    if (found.has("setup") && !found.has("registered")) found.add("place");
    if ((found.has("access") || found.has("inventory") || (found.has("inclusion") && found.has("volume"))) &&
        !found.has("registered")) {
      for (const key of ["remaining","unfinished","finished","progress"]) found.delete(key);
      found.add("scope");
    }
    if (found.has("registered")) found.add("record");
    if (found.has("target") && !found.has("registered")) {
      for (const key of ["fault","discrepancy","observed","record","remaining","unfinished","progress"]) found.delete(key);
      found.add("expect");
    }
    for (const rule of frames) {
      if ((rule.any.length && !matches(found,rule.any)) || matches(found,rule.unless)) continue;
      if(rule.expr.test(text)) {
        discard(...rule.drop);
        include(rule.name,...rule.add);
      }
    }
    if (matches(found, spec.outside)) found.add("outside");
    return found;
  }
  function lexical(text) {
    const values = new Map();
    for (const word of text.match(/[a-z]{2,}|[\u3400-\u9fff]+/g) || []) {
      if (word[0] > "z") {
        for (const [n, weight] of [[1, .65], [2, 1.4], [3, .8]]) {
          for (let i = 0; i <= word.length - n; i++) values.set(word.slice(i,i+n), weight);
        }
      } else if (!stop.has(word)) {
        const root = word.endsWith("s") && word.length > 4 ? word.slice(0,-1) : word;
        values.set(":"+root, 1.5);
        const framed = "^"+root+"$";
        for (let i=0; i<framed.length-2; i++) values.set(framed.slice(i,i+3),.58);
      }
    }
    let total = 0;
    for (const value of values.values()) total += value * value;
    const length = Math.sqrt(total) || 1;
    for (const [key,w] of values) values.set(key, w/length);
    return values;
  }
  const data = samples.map(([q, label, lang], i) => ({
    q, label, lang, keys: new Set(features[i]), lex:lexical(focus(q)), alpha:weights[i]
  }));
  const descending = (a,b) => b[0]-a[0] || (a[1] < b[1] ? 1 : a[1] > b[1] ? -1 : 0);
  function classify(raw) {
    const q = validate(raw), lang = han.test(q) ? "zh" : "en", text = focus(q);
    const keys = concepts(text), words = lexical(text), scores = labels.map(() => 0), near = [];
    for (const sample of data) {
      let hits = 0, cosine = 0;
      for (const name of keys) if (sample.keys.has(name)) hits++;
      const concepts = hits ? hits / Math.sqrt(keys.size * sample.keys.size) : 0;
      for (const [word, weight] of words) cosine += weight * (sample.lex.get(word) || 0);
      const similarity = .40 * concepts + .15 * concepts ** 2 + .35 * cosine + .10 * concepts * cosine;
      for (let j=0; j<scores.length; j++) scores[j] += similarity * sample.alpha[j];
      if (lang === sample.lang && q !== sample.q) near.push([+similarity.toFixed(6), sample.q, sample.label]);
    }
    const ranked = labels.map((name,i) => [+(scores[i]/scale).toFixed(8), name]).sort(descending);
    let choice = ranked[0][1], reason = "classified";
    if (ranked[0][0] < spec.minScore) { choice = "other"; reason = "insufficient"; }
    else if (ranked[0][0]-ranked[1][0] < spec.minGap) { choice = "other"; reason = "ambiguous"; }
    else if (choice === "other") reason = "out-of-scope";
    if (keys.size && Array.from(keys).every(key => spec.context.includes(key))) {
      choice = "other"; reason = "insufficient";
    }
    if (matches(keys,spec.unavailable)) { choice = "other"; reason = "out-of-scope"; }
    const whole = normalize(q), conditions = whole.replace(pattern.NOT_MOUNTED," ").replace(pattern.NO_PARTS," ");
    if (pattern.LEFT_INSTALLED.test(whole) || pattern.ASSEMBLY.test(conditions) || pattern.INSTALLED.test(conditions) ||
        pattern.ON_BOARD.test(conditions) || pattern.MOUNTED.test(conditions) || pattern.FIXED_PARTS.test(conditions)) {
      choice = "other"; reason = "assembled";
    }
    const supplied = whole.replace(pattern.CLEARED," ").replace(pattern.UNLINKED," ");
    if (pattern.NOT_ISOLATED.test(whole) || powered(supplied) || pattern.CONNECTED.test(supplied) ||
        pattern.ATTACHED.test(supplied) || pattern.ENERGIZED_PATH.test(supplied) || pattern.ATTACHED_EQUIPMENT.test(supplied)) {
      choice = "other"; reason = "powered";
    }
    near.sort(descending);
    return {choice, reason, ranked, nearest:near.slice(0,3)};
  }
  return {classify, validate, normalize, focus, concepts};
}
