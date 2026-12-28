'use strict'
// Keep edit history in the current browser only. No saved files, jobs or project
// revisions are rolled back. Each tool has an independent stack for its draft.
const edits=new Map(), maskCache=new WeakMap()
let canvasReady=Promise.resolve(), gesture=null, historyClock=0
function editKey(){
 if(tab==='batch')return 'batch'
 if(!p||!['cut','scene','swap','video','shop'].includes(tab))return ''
 return [p.id,master()?.id,tab].join('/')
}
function forgetDrafts(){
 for(const key of edits.keys())if(key!=='batch')edits.delete(key)
 gesture=null
}
function savedCutAction(){
 const stack=edits.get([p.id,master()?.id,'cut'].join('/'))
 if(stack?.undo.length)return btn('resumeCut','撤回上一步并继续抠图','undo','outline full','title="恢复为编辑草稿，已存母版保留"')
 return p.masters.length>1?btn('events','恢复历史母版','history','outline full'):''
}
async function saveCutDraft(){
 if(!el('screen'))throw Error('画布加载中')
 if(pathNodes.length){
  const step=historyStart('应用路径')
  applyTrace();historyFinish(step)
 }
 const stack=edits.get(editKey())
 const params={engine:cutLoaded||val('engine'),points:marks,box:focusBox,category:typeKey(),choices,tol:val('tol'),clean:yes('clean')}
 await update('master',{mask:paint.toDataURL(),glow:emit.toDataURL(),clean:yes('clean'),params})
 // The original source is unchanged, so earlier strokes remain reversible.
 // Other tools depend on the previous product bounds and must start fresh.
 forgetDrafts()
 if(stack){
  stack.current=captureEdit()
  edits.set(editKey(),stack)
 }
 await go('home')
 toast('已新增母版，旧版保留。衍生素材需复核。')
}
function historyBar(){
 return '<div class="historyBar" role="group" aria-label="编辑历史">'+
 btn('undo','撤回','undo','outline','disabled aria-keyshortcuts="Control+z"')+
 btn('redo','重做','redo','outline','disabled aria-keyshortcuts="Control+y"')+'</div>'
}
function updateHistoryButtons(){
 const stack=edits.get(editKey())
 for(const [k,t,keys] of [['undo','撤回','Ctrl+Z'],['redo','重做','Ctrl+Y / Ctrl+Shift+Z']]){
  const b=$('.historyBar [data-act="'+k+'"]')
  if(!b)continue
  const entries=stack?.[k],step=entries?.at(-1)
  b.disabled=!step||busy||!!gesture
  b.title=step?t+'「'+step.label+'」 · '+keys+' · 剩余 '+entries.length+' 步':'暂无可'+t+'的操作 · '+keys
 }
}
// Only alpha is used by the compositor. Reuse untouched layers across steps
// and keep a single byte per pixel for edited masks, even on large photos.
function remember(c){maskCache.delete(c)}
function readLayer(c){
 if(!maskCache.has(c)){
  const rgba=ctx(c).getImageData(0,0,c.width,c.height).data
  let data=null
  for(let i=3,j=0;i<rgba.length;i+=4,j++)if(rgba[i]){
   data??=new Uint8Array(c.width*c.height)
   data[j]=rgba[i]
  }
  maskCache.set(c,data)
 }
 return maskCache.get(c)
}
function restoreLayer(c,data){
 if(maskCache.has(c)&&maskCache.get(c)===data)return
 const g=ctx(c)
 if(!data)g.clearRect(0,0,c.width,c.height)
 else{
  if(data.length!==c.width*c.height)throw Error('底图尺寸已变化，请重新打开工具')
  const out=g.createImageData(c.width,c.height)
  out.data.fill(255)
  for(let i=3,j=0;i<out.data.length;i+=4,j++)out.data[i]=data[j]
  g.putImageData(out,0,0)
 }
 maskCache.set(c,data)
}
function editFields(){
 const root=tab==='batch'?'article':'#params'
 return $$(root+' input[id],'+root+' select[id],'+root+' textarea[id]').filter(e=>e.id!=='productType')
}
function values(){
 return Object.fromEntries(editFields().map(e=>[e.id,e.type==='checkbox'?e.checked:e.value]))
}
function fillValues(fields){
 for(const e of editFields()){
  if(!Object.hasOwn(fields,e.id))continue
  if(e.type==='checkbox')e.checked=fields[e.id]
  else e.value=fields[e.id]
  if(e.type==='range')e.nextElementSibling.value=+Number(e.value).toFixed(3)
 }
}
function captureEdit(){
 const fields=values()
 if(tab==='batch')return {fields,batch:structuredClone(batch),table:[...table],picked:[...picked]}
 const state={fields,opt:structuredClone(opt),aid}
 if(tab==='video')return {...state,board:readBoard(),audio,logo,sound:el('sound').textContent}
 if(tab==='shop')return {...state,logo,pages:$$('[data-page]').map(e=>e.dataset.page)}
 state.mode=drawMode
 if(el('screen')){
  state.paint=readLayer(paint)
  if(tab==='swap')state.protect=readLayer(protect)
  if(tab==='cut')state.emit=readLayer(emit)
 }
 if(tab==='cut')return {...state,...structuredClone({marks,focusBox,choices,chosenMask,missed,cutLoaded,pathNodes})}
 return {...state,roomFile,styleFile,spaceInfo,measure:measure?.slice(),suggest:$('.photobox [data-act^="suggest:"]')?.dataset.act}
}
function historyStart(label,field=false){
 const key=editKey(),stack=edits.get(key)
 if(!key||!stack||!label)return null
 return {key,label,before:field?stack.current:captureEdit(),time:++historyClock}
}
function trimHistory(){
 const used=new Set()
 let total=0
 function count(s){
  for(const a of [s.paint,s.emit,s.protect])if(a&&!used.has(a)){total+=a.byteLength;used.add(a)}
 }
 const all=[]
 for(const stack of edits.values()){
  count(stack.current)
  for(const list of [stack.undo,stack.redo]){
   if(list.length>40)list.splice(0,list.length-40)
   for(const entry of list)all.push({list,entry})
  }
 }
 for(const {list,entry} of all.sort((a,b)=>b.entry.time-a.entry.time)){
  count(entry.before)
  if(total>160*1024*1024&&list.length>1)list.shift()
 }
}
function historyFinish(step){
 const key=editKey()
 if(!key)return
 let stack=edits.get(key)
 if(!stack){stack={undo:[],redo:[]};edits.set(key,stack)}
 const current=captureEdit()
 if(step?.key===key){
  const old=step.before
  const meta=({paint,protect,emit,...rest})=>JSON.stringify(rest)
  if(old.paint!==current.paint||old.emit!==current.emit||old.protect!==current.protect||meta(old)!==meta(current)){
   stack.undo.push(step)
   stack.redo=[]
  }
 }
 stack.current=current
 trimHistory()
 updateHistoryButtons()
}
function finishGesture(){
 const item=gesture
 gesture=null
 if(item)historyFinish(item)
}
function setDraft(s){
 if(tab==='batch'){
  batch=structuredClone(s.batch);table=[...s.table];picked=new Set(s.picked)
  return
 }
 opt=structuredClone(s.opt);aid=s.aid
 if(tab==='video'){board=structuredClone(s.board);audio=s.audio;logo=s.logo}
 else if(tab==='shop')logo=s.logo
 else{
  drawMode=s.mode
  if(tab==='cut'){
   const a=structuredClone({...s,paint:null,emit:null})
   marks=a.marks;focusBox=a.focusBox;choices=a.choices;chosenMask=a.chosenMask
   missed=a.missed;cutLoaded=a.cutLoaded;pathNodes=a.pathNodes
  }else{
   roomFile=s.roomFile;styleFile=s.styleFile;spaceInfo=s.spaceInfo;measure=s.measure?.slice()
  }
 }
}
async function restoreEdit(s,force=false){
 const mount=tab==='scene'||tab==='swap'
 const rebuild=force||tab==='batch'||tab==='video'||(mount&&
  (roomFile!==s.roomFile||opt.preset!==s.opt.preset||opt.ratio!==s.opt.ratio||opt.anchor!==s.opt.anchor||!!el('screen')!==(s.paint!==undefined)))
 const panel=tab==='batch'?'article':'#params',scroll=$(panel)?.scrollTop||0
 const opened=$$(panel+' details').map(e=>e.open)
 setDraft(s)
 if(rebuild){
  render();await canvasReady
  setDraft(s)
  $$(panel+' details').forEach((e,i)=>e.open=!!opened[i])
  $(panel).scrollTop=scroll
 }
 fillValues(s.fields)
 if(tab==='batch')return
 if(tab==='shop'){
  for(const i of s.pages)el('pages').append($('[data-page="'+i+'"]'))
  return
 }
 if(tab==='video'){el('sound').textContent=s.sound;return}
 brush=+val('brush')||brush
 if(tab==='cut'){
  hard=+val('hard');back=val('back');setBack()
  el('choices').innerHTML=choiceHTML()
 }else if(s.suggest&&!$('.photobox [data-act^="suggest:"]')){
  $('.photobox').insertAdjacentHTML('beforeend',btn(s.suggest,'应用建议位置和阴影','','link'))
 }
 if(el('screen')&&s.paint!==undefined){
  restoreLayer(paint,s.paint)
  if(tab==='cut')restoreLayer(emit,s.emit)
  if(tab==='swap')restoreLayer(protect,s.protect)
 }
 paintMode(s.mode)
}
async function stepHistory(k){
 const stack=edits.get(editKey()),step=stack?.[k].at(-1)
 if(!step||gesture)return
 const now=captureEdit()
 try{await restoreEdit(step.before)}
 catch(e){await restoreEdit(now,true);throw e}
 stack[k].pop()
 stack[k==='undo'?'redo':'undo'].push({...step,before:now,time:++historyClock})
 toast((k==='undo'?'已撤回 · ':'已重做 · ')+step.label)
}
const actionLabels={
 smart:'重新智能识别',pickMask:'选择抠图结果',clearMarks:'清空识别点',unmark:'撤回识别点',
 auto:'重新抠图',soft:'细化边缘',reset:'重置蒙版',finishPath:'应用路径',popNode:'删去路径点',
 preset:'切换场景',calibrate:'尺寸校准',suggest:'应用位置和阴影',clear:'清空标记',
 clearroom:'切回内置场景',useRoom:'更换空间照片',snapshot:'使用现场照片',
 up:'移动镜头',move:'移动页面',all:'全选批次'
}
const fileLabels={room:'更换空间照片',style:'选择参考风格',logo:'导入品牌标识',audio:'导入音轨',batch:'添加批量图片',table:'导入表格'}
// Make the button available while typing. A continuous edit to one field is one step.
let typing=null
document.addEventListener('focusout',()=>typing=null)
document.addEventListener('input',e=>{
 const input=e.target
 if(busy||!editKey()||!input.matches('input[type=text],input[type=number]'))return
 const label=fieldLabel(input)
 if(!label)return
 const step=typing===input?null:historyStart(label,true)
 historyFinish(step)
 typing=input
})
function fieldLabel(e){
 if(!e.closest('#params,article')||!e.id||['productType','errors'].includes(e.id))return ''
 return e.closest('label')?.firstChild?.textContent.trim()||e.closest('label')?.textContent.trim().slice(0,18)||'调整选项'
}
window.addEventListener('keydown',e=>{
 if(!editKey()||el('dialog').open||!(e.ctrlKey||e.metaKey)||e.altKey)return
 const key=e.key.toLowerCase()
 if(key!=='z'&&key!=='y')return
 if(e.target.matches('textarea,input[type=text],input[type=number],[contenteditable=true]'))return
 e.preventDefault()
 if(!busy&&!gesture)guard(()=>stepHistory(key==='y'||e.shiftKey?'redo':'undo'))
})
