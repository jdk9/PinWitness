let p;
const deadline=Date.now()+18000;
do {
  p=await eda.dmt_Project.getCurrentProjectInfo();
  if(p?.data?.some(b=>b.pcb?.uuid && b.schematic?.page?.[0]?.uuid))break;
  await new Promise(resolve=>setTimeout(resolve,150));
} while (Date.now()<deadline);
if(!p || !['LineCheck-A','LineCheck-B'].includes(p.friendlyName)) throw Error('Unexpected project: '+(p?.friendlyName||'not ready'));
const b=p.data.find(el=>el.name==='Board1');
async function select(uid) {
 const id=await eda.dmt_EditorControl.openDocument(uid);
 if(!id||!await eda.dmt_EditorControl.waitForDocumentReady(id)) throw Error('Doc not ready');
 await eda.dmt_EditorControl.activateDocument(id);
}
const r={name:p.friendlyName};
await select(b.schematic.page[0].uuid);
r.sch=await eda.sch_Drc.check(true,false,false);
if(!r.sch)r.schReport=await eda.sch_Drc.check(true,false,true);
r.netlist=await (await eda.sch_ManufactureData.getNetlistFile('LineCheck','Protel2')).text();
await select(b.pcb.uuid);
r.pcb=await eda.pcb_Drc.check(true,false,false);
if(!r.pcb)r.pcbReport=await eda.pcb_Drc.check(true,false,true);
r.airs=(await eda.pcb_Document.getRatlines()).total;
r.pads={};
for(const c of await eda.pcb_PrimitiveComponent.getAll()){
 const pins=await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
 r.pads[c.getState_Designator()]=pins.map(q=>[q.getState_PadNumber?.()??q.getState_PinNumber?.()??q.getState_Number?.(),q.getState_Net(),q.getState_X(),q.getState_Y()]);
}
return r;
