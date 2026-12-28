'use strict'
let marks=[],focusBox=null,choices=[],chosenMask=0,missed=0,cutLoaded='',spaceInfo=null,stream=null,measure=null
function typeKey(){
 let card=p.card,desc=[card.category,card.name,card.series,card.material].join(' ')
 if(card.category&&db.types[card.category])return card.category
 let match=Object.keys(db.types).filter(k=>desc.includes(k)).sort((a,b)=>b.length-a.length)[0]
 return match||(/壁/.test(desc)?'壁灯':/水晶/.test(desc)?'水晶吊灯':/玻璃/.test(desc)?'玻璃吊灯':/线性/.test(desc)?'线性吊灯':/婚庆/.test(desc)?'婚庆吊灯':'通用')
}
function spec(){return db.types[typeKey()]}
function categorySelect(){
 return choose('productType','产品品类 · 选择后保存',Object.keys(db.types).map(t=>[t,t==='通用'?'通用 / 请选择品类':t]),typeKey())
}
let pathNodes=[]
function resetFocus(){marks=[];focusBox=null;choices=[];chosenMask=0;missed=0;cutLoaded='';pathNodes=[]}
function focusTools(){
 return title('智能抠图',btn('home','返回','','link'))+categorySelect()+
 '<div id="cutHint">'+note(spec().cut)+'</div>'+btn('smart','本地一键抠图 · 免费','cut','primary full')+
 '<div id="qHistory">'+qCutHistory()+'</div>'+btn('cloud:抠图','千问一键抠图 · 付费','spark','outline full')+
 `<div id="choices">${choiceHTML()}</div>`+
 grid(btn('mode:保留点','＋ 保留点','',drawMode==='保留点'?'active':'outline'),btn('mode:排除点','− 排除点','',drawMode==='排除点'?'active':'outline'),
 btn('mode:框选','框选主体','cut',drawMode==='框选'?'active':'outline'),btn('clearMarks','清空标记','','outline'))+
 row(btn('unmark','撤回一点','undo','link'),check('ghost','显示底图',false))+
 note('点选会重新分割整件产品，绿色保留，红色排除。放大后可用画笔修边。')+
 btn('saveMask','保存新版母版','check','dark full')+
 section('精确勾边与补线',grid(...['勾边保留','勾边去除','补细线','区域透光'].map(t=>btn('mode:'+t,t,'','outline')))+
 row(btn('popNode','退一点','undo','link'),btn('finishPath','应用路径','check','outline'))+
 range('wireWidth','线宽 px',4,1,40)+range('glass','透光比例',45,1,99)+
 note('依次点击轮廓的拐点后应用。补线沿路径恢复原片像素，透光只降低选区不透明度。'))
}
function tracing(){return ['勾边保留','勾边去除','补细线','区域透光'].includes(drawMode)}
function trace(g){
 g.beginPath()
 pathNodes.forEach(([x,y],i)=>i?g.lineTo(x,y):g.moveTo(x,y))
 if(drawMode!=='补细线')g.closePath()
}
function applyTrace(){
 const wire=drawMode==='补细线'
 if(!tracing()||pathNodes.length<(wire?2:3))throw Error('请先选择勾边模式并点出路径')
 remember(paint)
 const g=ctx(paint);g.save();trace(g);g.fillStyle=g.strokeStyle='#fff'
 if(wire){g.lineCap='round';g.lineJoin='round';g.lineWidth=+val('wireWidth');g.stroke()}
 else{
   if(drawMode!=='勾边保留')g.globalCompositeOperation='destination-out'
   if(drawMode==='区域透光')g.globalAlpha=+val('glass')/100
   g.fill()
 }
 g.restore();pathNodes=[];redraw()
}
function choiceHTML(){
 const a=choices[chosenMask]
 if(!a)return note('当前保留已有母版。识别后点击缩略图比较候选。')
 return `<div class="maskchoices">${choices.map((x,i)=>`<button data-act="pickMask:${i}" class="${i===chosenMask?'active':''}">${img(x.thumb)}<span>${esc(x.name)}</span></button>`).join('')}</div>`+note('主体占画面 '+a.coverage+'% · '+a.parts+' 个主要区域')+(missed?'<p class="warning">部分点没有匹配，请重新框选或手动修正。</p>':'')+
 a.warnings.map(t=>`<p class="warning">${esc(t)}</p>`).join('')
}
function picking(){return ['保留点','排除点','框选'].includes(drawMode)}
function showMarks(g,c){
 if(!picking()&&!tracing())return
 if(yes('ghost')){
  g.save();g.globalCompositeOperation='destination-over';g.globalAlpha=.32;g.drawImage(original,0,0);g.restore()
 }
 let k=1/(zoom*scaleFit||1)
 g.save();g.lineWidth=1.6*k
 if(tracing()){
  trace(g);g.strokeStyle='#f39422';g.fillStyle='#efa73322';g.stroke()
  if(drawMode!=='补细线')g.fill()
  for(let [x,y] of pathNodes){g.beginPath();g.arc(x,y,4*k,0,Math.PI*2);g.fillStyle='white';g.fill();g.stroke()}
  g.restore();return
 }
 if(focusBox){g.strokeStyle='#ffb638';g.setLineDash([6*k,5*k]);g.strokeRect(...focusBox);g.setLineDash([])}
 for(const [x,y,on] of marks){
  g.fillStyle=on?'#16805d':'#c64137';g.strokeStyle='white'
  g.beginPath();g.arc(x,y,8*k,0,2*Math.PI);g.fill();g.stroke()
  g.beginPath();g.moveTo(x-4*k,y);g.lineTo(x+4*k,y)
  if(on){g.moveTo(x,y-4*k);g.lineTo(x,y+4*k)}
  g.stroke()
 }
 g.restore()
}
async function chooseMask(i,clip){
 const im=await loadImg(choices[i].file)
 if(!el('screen')||tab!=='cut')return
 remember(paint);const g=ctx(paint);g.save()
 if(clip){g.beginPath();g.rect(...clip);g.clip()}
 g.clearRect(0,0,paint.width,paint.height);g.drawImage(im,0,0);g.restore()
 chosenMask=i;cutLoaded=choices[i].name
 el('choices').innerHTML=choiceHTML();redraw()
}
function showBusy(t){
 let s=el('stage');if(!s)return
 let b=document.createElement('div');b.className='processing';b.id='working';b.textContent=t;s.append(b)
}
async function recognize(edit=true,engine='精细识别',clip=null){
 if(edit&&!el('screen'))throw Error('请等画布加载完成')
 if(!edit)resetFocus()
 showBusy('正在本机分离主体与边缘…')
 try{
  let out=await act('segment',{engine,tol:+val('tol')||18,category:typeKey(),points:marks,box:focusBox})
  choices=out.choices;missed=out.miss;chosenMask=0
  if(edit){
    await chooseMask(0,clip)
    if(el('wipe')){el('wipe').value=0;el('wipe').nextElementSibling.value=0}
    redraw()
    toast('识别完成，可点选候选对比。保存后才会创建新版。')
  }else{
    const im=await loadImg(out.file),c=canvas(im.width,im.height);ctx(c).drawImage(im,0,0)
    let meta={engine:choices[0].name,category:typeKey(),choices}
    await update('master',{mask:c.toDataURL(),params:meta})
    toast('已保存候选母版，请检查边缘与遮挡')
    render()
  }
 }catch(e){
  if(edit)throw e
  tab='cut';drawMode='框选';render();toast('自动分割未完成，请框选目标。'+e.message)
 }finally{el('working')?.remove()}
}
function paintMode(t){
 if(t!==drawMode&&pathNodes.length&&!confirm('还有未应用的路径。放弃路径并切换工具？'))return
 if(t!==drawMode)pathNodes=[]
 drawMode=t
 document.querySelectorAll('[data-act^="mode:"]').forEach(b=>b.className=b.dataset.act==='mode:'+t?'active':'outline')
 if(el('lens'))el('lens').style.display='none'
 if(innerWidth<=790)el('app').className=''
 redraw()
}
async function regionAction(x,y,box){
 if(drawMode==='智能选旧灯'){
   showBusy('正在识别框内旧灯…')
   try{
    const f=await act('oldLamp',{room:roomFile,box,pad:+val('oldPad')})
    const a=await loadImg(f.file);remember(paint);ctx(paint).drawImage(a,0,0);redraw()
    toast('已标出旧灯，请检查吊线、旧光晕与倒影。')
   }finally{el('working')?.remove()}
   return
 }
 if(drawMode==='测量'){
  if(box[2]<4)throw Error('请从已知物体的左边拖到右边')
  measure=box;redraw()
  let length=+prompt('参考物的实际宽度是多少毫米？')
  if(length>0){
    let span=Math.round(length*paint.width/box[2])
    el('refmm').value=span;opt.refmm=span;opt.measure=box
    if(p.card.diameter||p.card.width||p.card.length)await click('calibrate')
    toast('当前画面估计宽度 '+span+' mm，请核对参考物与产品是否同一深度。')
  }
  return
 }
 if(drawMode==='局部重算')return recognize(true,val('engine'),box)
 if(drawMode==='框选'){
  if(box[2]<5||box[3]<5)throw Error('请拖动框住完整产品')
  focusBox=box;marks=[]
 }else{
  if(x<0||y<0||x>=paint.width||y>=paint.height)return
  marks.push([Math.round(x*10)/10,Math.round(y*10)/10,drawMode==='保留点'?1:0])
 }
 redraw();await recognize()
}
function placement(q,i){
 let c=p.card,k=typeKey(),a=c.anchor||spec().anchor
 let {x,y,size}=q
 if(a==='壁装')[x,y,size]=({5:[24,35,17],11:[52,40,21],1:[72,40,15]})[i]||[50,42,19]
 if(a==='台面')[x,y,size]=[50,({0:74,3:72,10:71})[i]||70,23]
 if(a==='落地')[x,y,size]=[({9:22,11:50,8:50,7:18,1:20,2:18})[i]||44,86,k==='花架'?26:k==='路引'?12:18]
 if(a==='顶装'&&y>25)y=8
 let mm=+(c.diameter||c.width||c.length)
 if(mm)size=Math.max(3,Math.min(88,Math.round(100*mm/q.mm)))
 return {preset:i,x,y,size,anchor:a,ratio:roomFile?'原幅':'4:5',category:k,light:spec().light,day:'日景',warm:true,room:roomFile,shadow:46,direction:18}
}
function roomActions(){
 return `<div class="photobox">${title('实拍空间',btn('photo','拍照 / 上传','camera','outline'))}${roomFile?row(img(roomFile,'tiny'),btn('clearroom','切回内置场景','','link')):note('可粘贴客户发来的照片，或打开电脑摄像头。')}${roomFile?btn('analyze','分析安装面与光向','spark','outline full'):''}${spaceInfo?note(esc(spaceInfo)):''}</div>`
}
function gallery(){
 const preferred=recommend()
 const cards=[...preferred,...db.presets.map((q,i)=>i).filter(i=>!preferred.includes(i))]
 openModal('场景库 · '+typeKey(),note('前三项按品类推荐。选择底图后可以手动校准安装点、比例及阴影。')+
  btn('photo','用自己的空间 · 拍照或上传','camera','primary full')+
  '<div class="gallery">'+cards.map(i=>presetButton(i)).join('')+'</div>')
}
function depthTools(swap){
 return section('安装校准',note(spec().check)+row(btn('mode:测量','画线量比例','','outline'),btn('mode:安装点','拖动安装点','','outline'))+
 check('guides','显示安装十字线',true)+
 (!swap&&opt.anchor==='落地'?choose('pairs','沿通道成对排布',[[0,'单件'],[1,'1 对'],[2,'2 对'],[3,'3 对'],[4,'4 对'],[5,'5 对']],opt.pairs||0)+range('horizon','消失点高度',opt.horizon??57,20,82):'')+
 range('shadow','接触阴影',opt.shadow??46)+range('direction','阴影偏移',opt.direction??18,-90,90))
}
function drawPlacement(g,w,h,left,top,dw,dh){
 let [l,t,r,b]=master().box
 g.save()
 g.shadowColor='rgba(25,18,9,'+opt.shadow/200+')'
 g.shadowOffsetX=dw*opt.direction/1000;g.shadowOffsetY=dw*.025;g.shadowBlur=dw*.032
 if(opt.anchor!=='壁装')g.shadowColor='transparent'
 function one(x,y,width,height){
  if(['落地','台面'].includes(opt.anchor)){
   g.fillStyle='rgba(25,18,9,'+opt.shadow/215+')'
   g.beginPath();g.ellipse(x+width*.5+width*opt.direction/1000,y+height*opt.ay/100,width*.35,width*.045,0,0,2*Math.PI);g.fill()
  }
  g.drawImage(fore,l,t,r-l,b-t,x,y,width,height)
 }
 if(opt.pairs&&opt.anchor==='落地'){
  let hy=h*opt.horizon/100,dx=Math.abs(w*(opt.x-50)/100)
  for(let j=opt.pairs-1;j>=0;j--){
   let z=1/(1+j*.57)
   for(let sign of [-1,1])one(w/2+sign*dx*z-dw*z*opt.ax/100,hy+(h*opt.y/100-hy)*z-dh*z*opt.ay/100,dw*z,dh*z)
  }
 }else one(left,top,dw,dh)
 g.restore()
 if(yes('guides')){
  let x=w*opt.x/100,y=h*opt.y/100,u=1/(zoom*scaleFit||1)
  g.save();g.strokeStyle='#fcae26';g.lineWidth=1.5*u;g.setLineDash([6*u,5*u])
  g.beginPath();g.moveTo(0,y);g.lineTo(w,y);g.moveTo(x,0);g.lineTo(x,h);g.stroke()
  g.setLineDash([]);g.beginPath();g.arc(x,y,7*u,0,2*Math.PI);g.fillStyle='#fff';g.fill();g.stroke()
  if(measure){g.beginPath();g.moveTo(measure[0],measure[1]);g.lineTo(measure[0]+measure[2],measure[1]);g.stroke()}
  g.restore()
 }
}


function photoDialog(){
 openModal('实拍空间 · 添加现场照片',
 `<div id="captureBox"><div class="capture">${icon('camera',36)}<b>拍摄安装位置或拖放房间照片</b><p>保留完整的顶面、墙面或地面，避开人物。</p>${grid(btn('room','选取照片','upload','primary'),btn('shootRoom','使用相机','camera','outline'))}</div></div>`+
 note('也可按 Ctrl + V 粘贴客户发来的现场照片。保留原画幅，照片将随当前产品保存到本机。')+
 ((p.rooms||[]).length?section('这款产品的实拍空间',`<div class="roomHistory">${p.rooms.map((r,i)=>`<button data-act="useRoom:${i}">${img(r.thumb)}<small>${r.w} × ${r.h}</small></button>`).join('')}</div>`):''))
}
function stopCamera(){stream?.getTracks().forEach(t=>t.stop());stream=null}
async function cameraOpen(){
 try{
  stream=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'},width:{ideal:2048}},audio:false})
  if(!el('dialog').open||!el('captureBox')){stopCamera();return}
  el('captureBox').innerHTML='<video id="live" autoplay playsinline muted></video>'+btn('snapshot','拍下现场','camera','primary full')
  el('live').srcObject=stream
 }catch(e){toast('当前相机不可用。请检查浏览器权限，或直接上传文件。')}
}
async function takePhoto(){
 let v=el('live')
 if(!v.videoWidth)throw Error('请等待摄像头就绪')
 let c=canvas(v.videoWidth,v.videoHeight);ctx(c).drawImage(v,0,0);stopCamera()
 let blob=await new Promise(resolve=>c.toBlob(resolve,'image/jpeg',.96))
 await files([new File([blob],'现场照片.jpg',{type:'image/jpeg'})],'room')
}
async function useRoom(i){
 const r=p.rooms[i]
 roomFile=r.file;spaceInfo=null;measure=null
 close()
 if(!p.confirmed){toast('实拍图已经保存，确认产品母版后即可搭配。');render();return}
 if(tab!=='swap')tab='scene'
 initScene(recommend()[0])
 drawMode='安装点';compare=false;layer='';aid=''
 el('app').className=''
 render()
 await roomAnalysis()
}
async function roomAnalysis(){
 let key=roomFile,anchor=opt.anchor
 if(!key)return
 let info=await act('analyze',{room:key,anchor})
 if(roomFile!==key||!['scene','swap'].includes(tab))return
 spaceInfo=(info.line?'检测到水平线位于 '+info.line+'%':'未确认安装面，按品类估计')+' · '+info.direction+'较亮 · 建议安装高度 '+info.y+'%。请拖动十字线核实。'
 if(info.direction==='均匀')spaceInfo=spaceInfo.replace('均匀较亮','两侧亮度接近')
 const box=$('.photobox')
 if(box){box.outerHTML=roomActions();$('.photobox').insertAdjacentHTML('beforeend',btn('suggest:'+info.y+':'+(info.direction==='右侧'?-26:info.direction==='左侧'?26:0),'应用建议位置和阴影','','link'))}
}
async function proof(){
 showBusy('正在计算遮挡、接触阴影与受光…')
 try{
   let out=await act('localProof',{opt:maskArgs(),swap:tab==='swap'})
   const fileset=[['成图',out.file],['实拍原图',roomFile],['去旧灯',out.clean],['保护区检查',out.heat]].filter(a=>a[1])
   openModal('精确预览 · 尚未入库',img(out.file,'proofImage')+row(...fileset.map(([t,f])=>btn('proofLayer:'+f,t,'','link')))+note(out.sourceSize.join(' × ')+' · '+out.instances.length+' 件产品'+(tab==='swap'?' · 保护区变化 '+out.protectedDiff+' 像素':'')+'。'+spec().check)+grid(btn('close','继续调整','','outline'),btn('compose','生成待审稿','check','primary')))
 }finally{el('working')?.remove()}
}
async function studioAction(k,v,t){
 switch(k){
 case 'gallery':return gallery()
 case 'popNode':pathNodes.pop();redraw();return
 case 'finishPath':return applyTrace()
 case 'filmstrip':case 'pagesPreview':return previewOutputs(k)
 case 'smart':marks=[];focusBox=null;paintMode('保留点');return recognize(true)
 case 'pickMask':return chooseMask(+v)
 case 'clearMarks':marks=[];focusBox=null;redraw();return
 case 'unmark':if(marks.length)marks.pop();else focusBox=null;redraw();return recognize(true)
 case 'photo':return photoDialog()
 case 'shootRoom':return cameraOpen()
 case 'snapshot':return takePhoto()
 case 'proof':return proof()
 case 'proofLayer':$('.proofImage').src=file(v);return
 case 'useRoom':return useRoom(+v)
 case 'analyze':return roomAnalysis()
 case 'suggest':
  for(let [k,n] of [['y',v],['direction',t]]){el(k).value=n;el(k).nextElementSibling.value=n}
  redraw();return
 case 'clearroom':roomFile='';spaceInfo=null;measure=null;initScene(recommend()[0]);tab='scene';drawMode='安装点';render();return
 case 'replaceHere':tab='swap';drawMode='智能选旧灯';initScene(recommend()[0]);render();return
 }
}
function cleanupStudio(){stopCamera()}
async function previewOutputs(k){
 const video=k==='filmstrip'
 showBusy(video?'正在排版镜头首尾帧…':'正在按实际参数排版…')
 try{
  const res=await act(k,{opt:video?videoOpt():shopOpt()})
  const html=video?note(res.dimensions.join(' × ')+' · '+res.duration+' 秒 · 点击画面查看细节')+
   res.shots.map(q=>section(q.start+' – '+q.end+' 秒 · '+esc(q.motion),
    '<div class="grid">'+q.pictures.map((f,i)=>'<a href="'+file(f)+'" target="_blank" rel="noopener">'+img(f,'proofImage')+(i?'结束帧':'起始帧')+'</a>').join('')+'</div>'+note('源图 '+q.source.join(' × ')))).join(''):
   res.missing.map(msg=>'<p class="warning">'+esc(msg)+'</p>').join('')+
   res.pages.map(([title,info])=>section(esc(title)+' · '+info.dimensions.join(' × '),'<a href="'+file(info.file)+'" target="_blank" rel="noopener">'+img(info.file,'proofImage')+'</a>')).join('')
  openModal(video?'分镜预览':'套图打样',html+grid(btn('close','返回调整','','outline'),btn(video?'makeVideo':'shop','生成待审稿','check','primary')))
 }finally{el('working')?.remove()}
}
window.addEventListener('DOMContentLoaded',()=>document.getElementById('dialog').addEventListener('close',cleanupStudio))
window.addEventListener('keydown',e=>{
 if(busy||gesture||el('dialog').open||!el('screen')||e.target.matches('input,textarea,select'))return
 if(['scene','swap'].includes(tab)&&e.key.startsWith('Arrow')){
  e.preventDefault()
  const step=historyStart('微调安装点')
  let k=['ArrowLeft','ArrowRight'].includes(e.key)?'x':'y'
  let length=k==='x'?paint.width:paint.height
  let amount=(e.shiftKey?10:1)*(['ArrowUp','ArrowLeft'].includes(e.key)?-1:1)
  el(k).value=(Math.round(+val(k)*length/100)+amount)*100/length
  el(k).nextElementSibling.value=(+val(k)).toFixed(1)
  redraw();historyFinish(step)
 }
 if(tab==='cut'&&e.ctrlKey&&e.key.toLowerCase()==='s'){
  e.preventDefault()
  guard(()=>click('saveMask'))
 }
})
