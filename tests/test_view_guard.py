"""Validate the offline report with the same packaged JS that a local user receives."""
import shutil
import unittest
from pinwitness import analysis, render
from pinwitness.native import load
from tests import test_lab_view as lab
from tests.support import A, B, point, artificial


@unittest.skipUnless(shutil.which("node"), "Optional JavaScript tests require Node.js")
class ViewGuardTests(unittest.TestCase):
    play=lab.InteractiveChecks.play

    def test_duplicate_keys_never_replace_existing_cells(self):
        doc=analysis.report(load(B),analysis.freeze(load(A)),diagnose=True)
        self.play(render.html(doc), r"""
        await upload({P012:"open",W001:"closed"});
        const old=JSON.stringify(results), before=cur;
        let asked=0;
        confirm=()=>{asked++;return true};
        const read=text=>$("upload").onchange({target:{files:[{text:async()=>text}]}});
        const header='{"schema":"pinwitness/log-1","plan":"'+p.id+'",';
        for(const bad of [
          '"results":{"P012":"open","P012":"closed"}}',
          '"results":{"P012":"open","\\u0050012":"closed"}}',
          '"results":{"P01\\u0032":"open", "P012"  : "closed"}}',
          '"results":{},"res\\u0075lts":{}}',
          '"plan":"'+p.id+'","results":{}}',
          '"schema":"pinwitness/log-1","results":{}}',
          '"nested":[{"k":"v","k":"v"}],"results":{}}',
          '"__proto__":1,"__proto__":0,"results":{}}'
        ]){
          await read(header+bad);
          assert.match($('toast').textContent,/字段重复/);
          assert.equal(JSON.stringify(results),old);
          assert.equal(cur,before);
          assert.equal(asked,0);
        }
        for(const bad of ['','null','[1]','{"plan":','{"results":{"P012":"closed"}}']){
          await read(bad);
          assert.match($('toast').textContent,/导入失败/);
          assert.equal(JSON.stringify(results),old);
          assert.equal(asked,0);
        }
        const harmless=JSON.stringify({note:'} {"plan":"z","plan":"z"} \\ "', rows:[{x:1},{x:1}],
          schema:'pinwitness/log-1',plan:p.id,results:{P012:'closed'}});
        await read(harmless);
        assert.equal(asked,1);
        assert.deepEqual(results,{P012:'closed'});
        """)

    def test_last_selected_file_wins_when_reads_finish_out_of_order(self):
        doc=analysis.report(load(B),analysis.freeze(load(A)),diagnose=True)
        self.play(render.html(doc), r"""
        let resume;
        const stale=$('upload').onchange({target:{files:[{text:()=>new Promise(resolve=>{resume=resolve})}]}});
        await upload({P012:'open'});
        const note=$('toast').textContent;
        resume(JSON.stringify({schema:'pinwitness/log-1',plan:p.id,results:{P012:'closed'}}));
        await stale;
        assert.deepEqual(results,{P012:'open'});
        assert.equal($('toast').textContent,note);
        """)

    def test_keyboard_and_readout_preserve_all_access_causes(self):
        board=artificial(point("XA.1","A",(0,0),"top"),point("XA.2","A",(1,2),"bottom"),
                         point("XA.3","A",(3,4),"both"),point("XA.4","B",(5,6)),
                         point("XA.5","A",(7,8),"top"),point("XA.6","A",(9,9)),
                         point("XA.7","",(9,10)))
        doc=analysis.report(board,face="bottom",nets=["A"],skip=["XA.2","XA.5"])
        doc["excluded"]=["XA.2","XA.5"]
        self.play(render.html(doc),r"""
        const find=q=>$('world').children.find(g=>g['data-key']===q);
        const guide=q=>find(q)['aria-label'];
        assert.match(guide("XA.1"),/顶面焊盘.*底面检查面不符/);
        assert.match(guide("XA.2"),/底面焊盘.*手动排除/);
        assert.match(guide("XA.3"),/双面焊盘.*本计划可达/);
        assert.match(guide("XA.4"),/网络未选/);
        assert.match(guide("XA.5"),/检查面不符.*手动排除/);
        assert.match(guide("XA.7"),/未分配网络/);
        assert.ok(!$('accessKey').hidden);
        const mark=q=>find(q).children.map(e=>[e.d,e.fill,e['stroke-dasharray']]);
        assert.notDeepEqual(mark("XA.1"), mark("XA.2"));
        assert.notDeepEqual(mark("XA.2"), mark("XA.3"));
        assert.notDeepEqual(mark("XA.2"), mark("XA.5"));
        const original=JSON.stringify(p);
        for(const key of ["Enter"," "]){
          let blocked=false;
          find("XA.5").onkeydown({key,preventDefault(){blocked=true}});
          assert.ok(blocked);
          assert.equal(document.activeElement,find("XA.5"));
          assert.match($('pinInfo').children[1].textContent,/检查面不符.*手动排除/);
          assert.equal(JSON.stringify(p),original);
        }
        assert.deepEqual(results,{});
        """)
