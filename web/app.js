'use strict'
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)]
const el=id=>document.getElementById(id), val=id=>el(id)?.value||'', yes=id=>!!el(id)?.checked
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const file=f=>f?'/file/'+f:''
const img=(f,cl='')=>`<img draggable="false" class="${cl}" src="${file(f)}" alt="">`
const btn=(act,title='',ic='',cl='',more='')=>`<button data-act="${act}" class="${cl}" ${more}>${icon(ic)}${title}</button>`
const ib=(act,ic,text)=>btn(act,'',ic,'icon',`title="${text}" aria-label="${text}"`)
const field=(k,name,def='',type='text',attr='')=>`<label>${name}<input type="${type}" id="${k}" value="${esc(def)}" ${attr}></label>`
const choose=(k,name,arr,v)=>`<label>${name}<select id="${k}">${arr.map(a=>{let [key,t]=Array.isArray(a)?a:[a,a];return `<option value="${esc(key)}" ${String(key)==String(v)?'selected':''}>${esc(t)}</option>`}).join('')}</select></label>`
const check=(k,t,c=false)=>`<label class="check"><input type="checkbox" id="${k}" ${c?'checked':''}>${t}</label>`
const range=(k,t,v,min=0,max=100)=>`<label class="range"><span>${t}</span><input id="${k}" type="range" step="${['x','y','ax','ay'].includes(k)?0.001:k==='size'?0.1:1}" min="${min}" max="${max}" value="${v}"><output>${v}</output></label>`
const row=(...s)=>'<div class="row">'+s.join('')+'</div>', grid=(...s)=>'<div class="grid">'+s.join('')+'</div>'
const note=t=>`<p class="note">${t}</p>`
const title=(t,right='')=>`<div class="between"><h3>${t}</h3>${right}</div>`
const section=(t,s)=>`<section>${title(t)}${s}</section>`
const ratios=['1:1','3:4','4:5','9:16','16:9'],views=['正面','侧面','细节','亮灯','灭灯'],kinds=['工厂实拍','白底图','透明 PNG / WebP','静态渲染']
const tabs=[['home','工厂上新'],['cut','AI 智能抠图'],['scene','AI 场景生成'],['swap','AI 指定场景换灯'],['video','AI 产品视频'],['shop','AI 电商套图'],['batch','AI 批量处理'],['library','产品库'],['tasks','任务中心']]
let db,p,tab='home',aid='',zoom=1,dx=0,dy=0,compare=false,back='棋盘',busy=false,tm,watch,activeJob,drawMode='保留',brush=30,hard=80,board=[],batch=[],table=[],picked=new Set(),recipe={},opt={},roomFile='',logo='',audio='',styleFile='',layer='',mFile='',lastQuery='',filter='全部',scaleFit=1,session=0
const src=()=>p?.sources[0],master=()=>p?.masters.at(-1),asset=()=>p?.assets.find(a=>a.id===aid)
const approved=()=>p.assets.filter(a=>['场景','换灯'].includes(a.kind)&&a.state==='通过')
function toast(t){(el('dialog').open?el('dialog'):document.body).append(el('toast'));el('toast').textContent=t;el('toast').classList.add('show');clearTimeout(tm);tm=setTimeout(()=>el('toast').classList.remove('show'),4200)}
async function api(action,d={},raw=false){
 let r=await fetch('/api/'+action,{method:'POST',headers:{'X-Studio':'1','X-Name':raw?encodeURIComponent(d.name):''},body:raw?d:JSON.stringify(d)})
 if(!r.ok)throw Error('本机服务错误 '+r.status)
 let v=await r.json();if(v.error)throw Error(v.error);return v.data
}
const act=(a,d={})=>api(a,{id:p?.id,rev:p?.rev,...d})
async function update(a,d={}){p=await act(a,d);return p}
function download(o,name){let a=document.createElement('a');a.href=file(o.file||o);a.download=name||o.name||o.file||o;a.click()}
function openModal(t,html){let d=el('dialog');document.body.append(el('toast'));d.innerHTML=title(t,ib('close','x','关闭'))+html;if(!d.open)d.showModal()}
function close(){document.body.append(el('toast'));el('dialog').close()}
async function guard(fn,label='',field=false){
 if(busy||gesture)return
 const step=historyStart(label,field)
 busy=true;document.body.classList.add('busy');updateHistoryButtons()
 try{
  await fn()
  await canvasReady
  historyFinish(step)
 }catch(e){
  if(step&&step.key===editKey()){
   try{await restoreEdit(step.before);historyFinish()}catch(err){console.error(err)}
  }
  toast(e.message);console.error(e)
 }finally{busy=false;document.body.classList.remove('busy');updateHistoryButtons()}
}
function showFile(action,multiple=false,accept='image/jpeg,image/png,image/webp',folder=false){
 let input=el('file');input.removeAttribute('capture');input.value='';input.multiple=multiple;input.accept=accept;input.webkitdirectory=folder
 input.onchange=()=>guard(()=>files([...input.files],action),fileLabels[action]);input.click()
}
async function files(list,action='new'){
 if(!list.length)return
 if(action==='table'){table=await api('table',list[0],true);pair();render();return}
 if(action==='audio'){audio=(await api('audio',list[0],true)).file;toast('音轨已载入');el('sound').textContent=list[0].name;return}
 if(action==='batch'||(list.length>1&&action==='new')){
   const entering=tab!=='batch'
   tab='batch'
   if(entering){
    db=await api('init')
    render()
    const previous=edits.get('batch')?.current
    if(previous)fillValues(previous.fields)
    historyFinish()
   }
   const first=entering?historyStart('添加批量图片'):null
   for(let [i,f] of list.entries()){
    if(!/\.(jpe?g|png|webp)$/i.test(f.name)&&!f.type.startsWith('image/'))continue
    toast('正在读取 '+(i+1)+' / '+list.length)
    try{batch.push(await api('upload',f,true))}catch(e){batch.push({name:f.name,error:e.message})}
   }
   pair();render();if(first)historyFinish(first);return
 }
 let u=await api('upload',list[0],true)
 if(action==='new'){await enter(await api('new',{upload:u.id}));return}
 if(action==='room'){stopCamera();await update('attachRoom',{upload:u.id});await useRoom(p.rooms.length-1);return}
 if(action==='style'){styleFile=u.file;toast('已选择风格图，提交前可查看发送范围');return}
 if(action==='logo'){logo=u.file;toast('已选择品牌标识');return}
 if(action==='ref'){await update('reference',{upload:u.id,view:val('refview')});cardModal()}
}
async function enter(proj){
 forgetDrafts();resetFocus();spaceInfo=null;measure=null
 el('app').className=''
 p=proj;aid='';tab='home';layer='';opt={};board=[];roomFile='';styleFile='';audio='';compare=false;activeJob=null
 localStorage.setItem('pid',p.id);close();db=await api('init');render()
 if(!master())await cut()
}
function nav(){
 return `<aside><div class="brand"><b>${icon('lamp',25)}</b>灯影 <em>AI</em></div>
 ${btn('new','新建上新','plus','dark full')}
 <nav>${tabs.map(([k,t],i)=>(i===1?'<small>美工工具</small>':i===7?'<small>项目管理</small>':'')+btn('tab:'+k,t,tabs[i][0],tab===k?'active':'')).join('')}</nav>
 <div class="foot">${btn('settings','模型与设置','gear')}<div class="status"><i></i>本地服务已连接</div></div></aside>`
}
function header(){
 const t=tabs.find(a=>a[0]===tab)[1]
 return `<header><div class="row">${ib('menu','menu','菜单')}<strong>${t}</strong>${icon('right',14)}<span class="crumb">${esc(p?.card.name||src()?.name||'新建项目')}</span>${p?ib('card','edit','编辑资料'):''}</div><div class="row">
 ${editKey()?historyBar():`<span class="saved">${icon('cloud',16)}${p?'已保存至本机':'本地工作区'}</span>`}
 ${btn('review','审核清单'+(p?.assets.length?' · '+p.assets.filter(a=>a.state==='待复核').length:''),'tasks','outline')}
 ${btn('export','导出','down','dark')}${ib('drawer','panel','参数面板')}</div></header>`
}
function exampleRoom(i){return `<div class="room tile${i}"><img src="/lamp.png" alt=""></div>`}
function empty(){
 return `<div class="drop" id="drop"><div class="hero"><span></span><img src="/lamp.png" alt="示例吊灯"><span></span></div>
 <h1>拖入灯具原图，开始上新</h1><p>支持 JPG、PNG、WebP，可多选或直接粘贴</p>
 <div class="row">${btn('new','上传灯具原图','upload','primary large')}${btn('sample','试用示例','play','outline large')}</div>
 </div>`
}
function workflow(){
 const steps=[['上传灯具原图','一张全貌照即可开始'],['确认产品与母版','核对灯体结构，精修抠图'],['制作上新素材','生成场景、视频与电商套图'],['审核并导出','勾选通过的版本，打包归档']]
 return `<div class="panelHeading">${icon('batch')}上新流程</div><section class="steps">${steps.map(([a,b],i)=>`<div class="step"><b>${i+1}</b><div><strong>${a}</strong><p>${b}</p></div></div>`).join('')}</section>
 <section>${title('场景预览','<small>示例</small>')}<div class="examples">${['现代餐厅','法式客厅','暖白卧室'].map((t,i)=>`<button data-act="example:${i}">${exampleRoom(i)}${t}</button>`).join('')}</div></section>
 <section class="tip">${title(icon('camera')+'拍摄建议')}<p>拍全灯体、吊线和底盘，尽量使用干净背景，避免强光过曝或遮挡。</p></section>`
}
function toolbar(){
 return `<div class="toolbar"><div class="row">${btn('work','工作画布','grid',!compare?'on':'')}${btn('compare','原片对比','compare',compare?'on':'')}</div><div class="row zoom">${ib('minus','minus','缩小')}${btn('z100','100%','','','id="zoom"')}${ib('plus','plus','放大')}<i></i>${ib('fit','fit','适应画布')}${ib('big','fit','全屏查看')}</div></div>`
}
function strip(){
 let versions=p?[{id:'source',file:src().file,title:'原片'},...p.masters.map(m=>({id:'m'+m.id,file:m.file,title:'母版 v'+m.version})),...p.assets.map(a=>({...a,file:a.cover||a.file}))]:[]
 let remove=asset()&&tab==='home'?btn('removeAsset:'+aid,'删除素材','trash','link danger'):''
 return `<footer>${title('素材版本 <small>'+versions.length+'</small>',p?row(remove,btn('events','操作记录','history','link')):'')}
 <div class="film">${btn('new','','plus','add','title="添加新款"')}${versions.length?versions.map(v=>`<button class="frame ${v.id===(aid||'m'+master()?.id)?'chosen':''}" data-act="version:${v.id}">${img(v.file)}<span>${esc(v.title)}${v.version?' v'+v.version:''}</span>${v.state?'<small>'+v.state+'</small>':''}</button>`).join(''):'<p>上传原图后，母版和生成的素材会按版本保存在这里</p>'}</div></footer>`
}
function projectPanel(){
 let c=p.card,m=master(),a=asset()
 return title('产品信息',row(btn('card','编辑','edit','link'),btn('removeProduct:'+p.id,'删除产品','trash','link danger')))+`<div class="product">${img(src().thumb)}<div><strong>${esc(c.name||'未命名灯具')}</strong><p>${esc(c.sku||'待补款号')} · ${esc(c.variant||'单规格')}</p></div></div>`+
 note(src().w+' × '+src().h+' · '+esc(src().kind)+' · '+esc(src().view))+
 categorySelect()+note(spec().check)+btn('photo','实拍空间 · 拍照 / 上传','camera','primary full')+
 (a?assetPanel(a):section('母版核对',note([...src().warnings,...(m?.warnings||[])].join('。')||'请对照原片，检查灯头、吊线、镂空和玻璃边缘。')+
 btn('tab:cut','本地抠图与精修 · 免费','cut','primary full')+btn('cloud:抠图','千问一键抠图 · 付费','spark','outline full')+savedCutAction()+btn('cloud:识别','云端识别','spark','link')+
 (m?(p.confirmed?`<p class="good">✓ 母版 v${m.version} 已确认</p>`:btn('confirm','确认主体与母版','check','primary full')):btn('auto','自动抠图','spark','primary full')))+
 section('上新素材',note(p.confirmed?'选择方向后本地合成，所有候选需审核。':'先确认母版，再复用到全部素材。')+btn('quick','一键上新','spark','primary full')+grid(btn('tab:scene','场景生成','scene','outline'),btn('tab:swap','指定换灯','swap','outline'),btn('tab:video','做视频','video','outline'),btn('tab:shop','做套图','shop','outline'))))+
 section('项目记录',btn('events','查看历史与归档','history','outline full')+btn('review','审核与完成上新','tasks','dark full'))
}
function assetPanel(a){
 let swap=a.kind==='换灯'
 return section(esc(a.title)+' · v'+a.version,`<p class="badge">${a.state==='旧版'?'基于旧版，待复核':a.state} · 需人工审核</p>`+
 (swap?grid(...[['原空间',a.params.room],['去灯底图',a.clean],['替换结果',a.file],['差异热图',a.heat],['允许区',a.zone],['受光区',a.lightMap]].map(([t,v])=>btn('layer:'+v,t,'','outline')))+note('保护区差异 '+a.protectedDiff+' 像素'):'')+
 (a.inspection?'<pre>'+esc(a.inspection)+'</pre>':'')+(a.dimensions?note(a.dimensions.join(' × ')+(a.fps?' · '+a.fps+' fps · '+a.duration+' 秒':'')):'')+
 (a.issues||[]).map(q=>btn('seek:'+q.t,q.t+'s '+q.issue,'play','link')+row(img(q.before,'tiny'),img(q.after,'tiny'))).join('')+
 (a.state!='旧版'?grid(btn('pass:'+a.id,'通过并选入','check','primary'),btn('reject:'+a.id,'退回','undo','outline')):'')+
 grid(btn('fav:'+a.id,a.favorite?'已收藏':'收藏','star','outline'),btn('save:'+a.file,'下载','down','outline'))+
 (['场景','换灯'].includes(a.kind)?grid(btn('tab:video','做视频','video','outline'),btn('tab:shop','做套图','shop','outline'),btn('other','换一间房','swap','outline'),btn('again','只改这一处','edit','outline')):btn('again','重做此项','redo','outline full'))+
 (a.kind!=='视频'?btn('cloud:质检','独立视觉质检','spark','link'):'')+`<details><summary>生成依据与参数</summary><pre>${esc(JSON.stringify(a,null,2))}</pre></details>`)
}


function cutPanel(){
 return focusTools()+
 section('手工精修',grid(...['保留','去除','发光区','局部重算','平移','放大镜'].map(t=>btn('mode:'+t,t,'',drawMode===t?'active':'outline')))+range('brush','笔刷',brush,1,240)+range('hard','硬度',hard)+range('opacity','不透明度',100,5)+row(btn('reset','重置','','link'),btn('soft','细化边缘','','link'))+check('clean','去白边杂色（白底图）'))+
 section('边缘检查',choose('back','预览底色',['棋盘','纯白','纯黑','中灰','真实场景'],back)+range('wipe','原片滑杆',0)+row(btn('z100','100%','','outline'),btn('z200','200%','','outline'),btn('fit','适应','','outline'))+note('玻璃和链节需深浅底复核。滚轮缩放，按住空格平移。'))+
 `<details><summary>其他分割方法</summary>${choose('engine','重算方法',['自动','精细识别','U²-Net','GrabCut','底色'])}${range('tol','背景容差',18,3,100)}${btn('auto','按此方法重算','spark','outline full')}</details>`+
 (master()?grid(btn('save:'+master().mask,'蒙版','down','outline'),btn('save:'+master().white,'白底图','down','outline')):'')
}
function recommend(){
 return spec().scenes
}
function initScene(i){
 opt=placement(db.presets[i],i);measure=null
}
function readOpt(){
 for(let k of ['x','y','size','light','ax','ay','shadow','direction','pairs','horizon'])if(el(k))opt[k]=+val(k)
 for(let k of ['day','anchor','ratio'])if(el(k))opt[k]=val(k)
 opt.warm=val('warm')!=='冷光';opt.wide=val('wide')==='扩大光影范围'
 opt.room=roomFile
 if(yes('useTint'))opt.tint=val('tint');else delete opt.tint
 return opt
}
function presetButton(i){
 let q=db.presets[i]
 return `<button data-act="preset:${i}" class="preset ${opt.preset===i?'active':''}">${`<div class="room tile${q.tile}"></div>`}<div><strong>${q.name}</strong><small>${q.why}</small></div></button>`
}
function scenePanel(){
 let swap=tab==='swap'
 if(opt.preset==null)initScene(recommend()[0])
 let q=db.presets[opt.preset]
 return title(swap?'指定场景换灯':'摄影方案',btn('recipe','存为配方','plus','link'))+
 (swap?'':note('免费使用内置场景或实拍照片，调整后点击下方「本地合成」。')+btn('cloud:商品场景','千问 AI 生图 · 付费','spark','outline full'))+roomActions()+(swap?'':btn('gallery','浏览全部 12 个场景','grid','outline full'))+note(typeKey()+' · '+spec().check)+
 (swap?section('原空间 + 本厂灯具',btn('switch','锁房换款','swap','link')+grid(...['智能选旧灯','清除旧灯','清除框','保护前景','擦除标记','安装点','平移'].map(t=>btn('mode:'+t,t,'',drawMode===t?'active':'outline')))+range('oldPad','选区外扩',6,1,36)+range('brush','笔刷',brush,1,240)+row(btn('clear','清空标记','','link'))+choose('wide','变化范围',['严格局部','扩大光影范围'],opt.wide?'扩大光影范围':'严格局部')+note('红色清除，绿色保护。空白处可直接加灯。扩大范围先检查受光预览。')+btn('cloud:修补','云端局部修补 · 付费','spark','link')):
 (roomFile?btn('replaceHere','这张照片有旧灯，去换灯','swap','outline full'):`<div class="options">${recommend().map(presetButton).join('')}</div>`+choose('preset','全部 12 个场景',db.presets.map((q,i)=>[i,q.name+' · '+q.type]),opt.preset))+choose('ratio','成片画幅',roomFile?['原幅',...ratios]:ratios,opt.ratio)+
 (roomFile?'':btn('style','选择参考风格图','scene','link')+btn('cloud:空景','千问生成空景 · 付费','spark','outline full')+note(q.style)))+
 section('安装与比例',choose('anchor','安装方式',['顶装','壁装','落地','台面'],opt.anchor)+range('x','水平位置',opt.x)+range('y','安装高度',opt.y)+range('size','灯宽 %',opt.size,3,98)+
 `<details><summary>校准尺寸与锚点</summary>${field('refmm','画面实际宽度 mm',q.mm,'number')}${btn('calibrate','用产品尺寸换算','','outline')}${range('ax','锚点 X',opt.ax??50)}${range('ay','锚点 Y',opt.ay??({顶装:0,壁装:50,台面:100,落地:100}[opt.anchor]))}</details>`+note('拖动定位，方向键微调 1 像素，Shift 加速。比例为视觉估计。'))+
 section('光影融合',grid(swap?'':choose('day','时间',['日景','黄昏','夜景'],opt.day),choose('warm','色调',['暖光','冷光'],opt.warm?'暖光':'冷光'))+range('light','受光示意',opt.light)+
 (swap?'':row(check('useTint','墙面调色',!!opt.tint),field('tint','',opt.tint||'#af926b','color'))+row(btn('mode:墙面','涂抹局部','','outline'),btn('clear','清空','','link'))))+
 depthTools(swap)+btn('proof','精确预览与对照','compare','outline full')+
 btn('compose',swap?'合成换灯 · ¥0':'本地合成 · ¥0','spark','primary full')
}
function sceneSelect(){return choose('scene','通过的场景',[[ '', '自动选择最近通过项'],...approved().map(a=>[a.id,a.title+' v'+a.version])],aid)}
function videoPanel(){
 const opts=[...p.sources.map(s=>[s.file,s.view]),[master().white,'白底母版'],...approved().map(a=>[a.file,a.title+' v'+a.version])]
 return title('视频分镜',btn('recipe','存为配方','plus','link'))+sceneSelect()+grid(choose('seconds','片长（秒）',[6,10,15],opt.seconds||6),choose('ratio','画幅',['9:16','16:9','1:1'],opt.ratio||'9:16'))+
 section('保真剪辑 · 24 fps',board.map((s,i)=>`<div class="shot">${row(img(s.file,'tiny'),choose('f'+i,'镜头 '+(i+1),opts,s.file),ib('up:'+i,'undo','上移'))}${grid(choose('motion'+i,'运镜',['全景推近','渐亮','细节平移','全景平移','定版'],s.motion),field('sec'+i,'秒',s.seconds,'number','min="1" max="15"'))}${btn('single:'+i,'只做此镜头 · ¥0','','link')}</div>`).join(''))+
 check('brand','片尾加入已确认品牌、品名、款号',opt.brand)+btn('logo','导入 Logo','upload','link')+
 btn('audio','导入授权音轨','upload','outline full')+`<p id="sound">${audio?'已载入，自动淡入淡出':'默认静音'}</p>`+range('volume','音量',40)+
 btn('filmstrip','预览每镜首尾帧','play','outline full')+
 btn('makeVideo','保真剪辑 · ¥0','video','primary full')+btn('cloud:动态','AI 动态镜头 · 付费','spark','outline full')+note('云端以已通过场景为首帧，独立输出静音候选。')
}
function shopPanel(){
 return title('电商套图',btn('recipe','存为配方','plus','link'))+
 choose('use','用途',['国内电商','批发画册','跨境英文版','朋友圈'],opt.use)+sceneSelect()+choose('template','版式',[[0,'克制留白'],[1,'暖调家居'],[2,'深色高端']],opt.template)+
 grid(field('width','宽度 px',opt.width||1080,'number'),choose('ratio','画幅',ratios,opt.ratio||'1:1'))+range('margin','留白 %',opt.margin||7,2,18)+
 row(check('useBg','自定义底色',!!opt.bg),field('bg','',opt.bg||'#ffffff','color'))+
 section('页面顺序',`<div id="pages">${(opt.pages?.length===7?opt.pages:[0,1,2,3,4,5,6]).map(i=>`<div class="between" data-page="${i}">${check('page'+i,['白底主图','场景主图','材质细节','尺寸图','亮灭对比','核心卖点','规格表'][i],opt.pages?opt.pages.includes(i):true)}${ib('move:'+i,'undo','上移')}</div>`).join('')}</div>`+check('long','附详情长图（自动分段）',opt.long)+
 `<details><summary>尺寸引线端点</summary>${range('left','左端',opt.line?.[0]??14)}${range('right','右端',opt.line?.[1]??86)}</details>`)+row(btn('card','编辑资料文案','edit','link'),btn('logo','品牌标识','upload','link'))+note('仅使用已确认资料。缺少必要参数的页面将跳过。')+btn('pagesPreview','逐页预览与检查','grid','outline full')+btn('shop','排版并生成 · ¥0','shop','primary full')
}
function panel(){
 if(!p)return workflow()
 return ({home:projectPanel,cut:cutPanel,scene:scenePanel,swap:scenePanel,video:videoPanel,shop:shopPanel}[tab])()
}
function render(){
 session++;let seq=session
 zoom=1;dx=dy=0;canvasReady=Promise.resolve()
 let full=['library','batch','tasks'].includes(tab)
 let center=full?`<article>${tab==='library'?libraryView():tab==='batch'?batchView():taskView()}</article>`:
 `<main>${toolbar()}<div id="stage" class="${p?'filled':''}">${p?'':empty()}</div>${strip()}</main><div id="params"><div class="drawerBar">${btn('hide','返回画布','x','outline')}</div>${panel()}</div>`
 el('app').innerHTML=nav()+`<div id="workspace">${header()}<div class="content">${center}</div></div><div id="shade" data-act="hide"></div>`
 if(!full&&p){canvasReady=loadCanvas(seq);canvasReady.catch(e=>toast(e.message));$('.chosen')?.scrollIntoView({block:'nearest',inline:'nearest'})}
 if(activeJob)jobBanner()
 if(['scene','swap'].includes(tab)&&el('params'))el('params').scrollTop=0
}
function loadImg(f){return new Promise((res,rej)=>{let a=new Image;a.onload=()=>res(a);a.onerror=()=>rej(Error('无法读取图片'));a.src=file(f)})}
let original,baseImage,lightImage,paint,emit,protect,fore,sceneBase
function canvas(w,h){let c=document.createElement('canvas');c.width=w;c.height=h;return c}
function ctx(c){return c.getContext('2d',{willReadFrequently:true})}
function fit(){
 if(!el('surface'))return
 let v=el('viewport'),s=el('surface')
 scaleFit=Math.min((v.clientWidth-32)/s.offsetWidth,(v.clientHeight-32)/s.offsetHeight)
 transform()
}
function transform(){
 let s=el('surface');if(!s)return
 s.style.transform=`translate(-50%,-50%) translate(${dx}px,${dy}px) scale(${zoom*scaleFit})`
 if(tab==='cut'&&(picking()||tracing())&&el('screen')&&paint)redraw()
 el('zoom').textContent=Math.round(zoom*scaleFit*100)+'%'
}
async function loadCanvas(seq){
 let stage=el('stage'),a=asset(),m=master(),editing=tab==='cut',mount=['swap','scene'].includes(tab)
 let srcFile=layer||(aid==='source'?src().file:aid.startsWith('m')?p.masters.find(t=>'m'+t.id===aid)?.file:a?.file||m?.file||src().file)
 if(tab==='video')srcFile=board[0]?.file||m.white
 if(tab==='shop')srcFile=m.white
 if(tab==='swap'&&!roomFile){stage.innerHTML=`<div class="drop"><h2>拍照或上传原空间图</h2><p>保留机位与家具，使用已确认的灯具母版</p>${btn('photo','拍照或上传空间图','upload','primary')}</div>`;return}
 if(mount)srcFile=(tab==='swap'||opt.ratio==='原幅')?roomFile:(await act('preview',{opt})).file
 if(editing)srcFile=mFile||m?.file||src().file
 if(seq!==session)return
 if(srcFile.endsWith('.mp4')){stage.innerHTML=`<video controls playsinline src="${file(srcFile)}"></video>`;return}
 let base=await loadImg(srcFile),orig=editing?await loadImg(src().file):null,product=mount?await loadImg(m.file):null
 if(seq!==session)return
 let w=base.width,h=base.height
 stage.innerHTML=(compare?`<div class="compare">${img(src().file)}<small>原片</small></div>`:'')+`<div id="viewport"><div id="surface"><canvas id="screen" width="${w}" height="${h}"></canvas></div></div><div id="lens"></div>`
 original=orig;baseImage=base;fore=product;paint=canvas(w,h);emit=canvas(w,h);protect=canvas(w,h)
 if(editing){
  ctx(paint).drawImage(base,0,0);setBack()
  if(m?.glow){
    let gl=await loadImg(m.glow)
    if(seq!==session)return
    let g=ctx(emit);g.drawImage(gl,0,0);let data=g.getImageData(0,0,w,h)
    for(let i=0;i<data.data.length;i+=4)data.data[i+3]=data.data[i]
    g.putImageData(data,0,0)
  }
 }
 if(mount){
  for(let [key,c] of [['erase',paint],['protect',protect],['area',paint]])if(opt[key]&&opt.room===roomFile){
   let im=await loadImg(opt[key]);if(seq!==session)return
   ctx(c).drawImage(im,0,0);let data=ctx(c).getImageData(0,0,w,h)
   for(let i=0;i<data.data.length;i+=4)data.data[i+3]=data.data[i]
   ctx(c).putImageData(data,0,0)
  }
 }
 redraw();fit();bindPaint()
}
function setBack(){
 let s=el('surface')
 s.className=back==='棋盘'?'checker':back==='真实场景'?'real':''
 s.style.backgroundColor=({'纯白':'white','纯黑':'black','中灰':'#888'})[back]||''
}
function overlay(g,c,color,alpha=.48){
 let t=ctx(c),tmp=canvas(c.width,c.height),b=ctx(tmp)
 b.drawImage(c,0,0);b.globalCompositeOperation='source-in';b.fillStyle=color;b.fillRect(0,0,c.width,c.height)
 g.save();g.globalAlpha=alpha;g.drawImage(tmp,0,0);g.restore()
}
function redraw(){
 let c=el('screen');if(!c)return
 let w=c.width,h=c.height,g=ctx(c)
 g.clearRect(0,0,w,h)
 if(tab==='cut'){
  g.drawImage(original,0,0);g.globalCompositeOperation='destination-in';g.drawImage(paint,0,0);g.globalCompositeOperation='source-over'
  if(drawMode==='发光区')overlay(g,emit,'orange')
  showMarks(g,c)
  let ww=w*+val('wipe')/100
  if(ww){g.clearRect(0,0,ww,h);g.drawImage(original,0,0,ww,h,0,0,ww,h)}
 }else if(['scene','swap'].includes(tab)){
  readOpt()
  g.save();g.filter='brightness('+({日景:1,黄昏:.78,夜景:.46}[opt.day]||1)+')';g.drawImage(baseImage,0,0);g.restore()
  let [l,t,r,b]=master().box,scale=Math.min(w*opt.size/100/(r-l),h*(opt.anchor==="落地" ? .84 : opt.anchor==="台面" ? .68 : .88)/(b-t)),dw=(r-l)*scale,dh=(b-t)*scale
  let x=w*opt.x/100-dw*opt.ax/100,y=h*opt.y/100-dh*opt.ay/100
  if(yes('useTint'))overlay(g,paint,val('tint'),.5)
  if(opt.light&&(tab==='scene'||opt.wide)){
    let grad=g.createRadialGradient(x+dw/2,y+dh,0,x+dw/2,y+dh,dw*.8)
    grad.addColorStop(0,opt.warm?'#ffdea9':'#dfebff');grad.addColorStop(1,'transparent')
    g.save();g.globalAlpha=opt.light/150;g.fillStyle=grad;g.fillRect(0,0,w,h);g.restore()
  }
  drawPlacement(g,w,h,x,y,dw,dh)
  overlay(g,paint,tab==='swap'?'red':'#fabc38',yes('useTint')?.08:.45);overlay(g,protect,'#17ad73')
 }else g.drawImage(baseImage,0,0)
}


let space=false
function bindPaint(){
 const c=el('screen'),v=el('viewport')
 let down=null,last,target,moving
 const pt=e=>{let r=c.getBoundingClientRect();return [(e.clientX-r.left)*c.width/r.width,(e.clientY-r.top)*c.height/r.height]}
 function stroke(pos){
  let g=ctx(target),r=brush/2,n=Math.max(1,Math.ceil(Math.hypot(pos[0]-last[0],pos[1]-last[1])/(r*.4)))
  g.save()
  if(['去除','擦除标记'].includes(drawMode))g.globalCompositeOperation='destination-out'
  g.globalAlpha=(+val('opacity')||100)/100
  for(let i=1;i<=n;i++){
   let x=last[0]+(pos[0]-last[0])*i/n,y=last[1]+(pos[1]-last[1])*i/n
   let grad=g.createRadialGradient(x,y,0,x,y,r)
   grad.addColorStop(0,'white');grad.addColorStop(Math.min(.99,hard/100),'white');grad.addColorStop(1,'transparent')
   g.fillStyle=grad;g.fillRect(x-r,y-r,r*2,r*2)
  }
  g.restore();last=pos;redraw()
 }
 v.onpointerdown=e=>{
  if(busy||gesture||e.button>1)return
  v.setPointerCapture(e.pointerId);down=last=pt(e)
  moving=space||drawMode==='平移'||!['scene','swap','cut'].includes(tab)||e.button===1
  if(moving)return
  gesture=historyStart(drawMode==='安装点'?'移动安装点':drawMode)
  if(tab==='cut'&&tracing()){if(down[0]>=0&&down[1]>=0&&down[0]<c.width&&down[1]<c.height)pathNodes.push(down);down=null;redraw();finishGesture();return} 
  target=drawMode==='保护前景'?protect:drawMode==='发光区'?emit:paint
  if(['保留点','排除点','智能选旧灯','测量','放大镜','框选','清除框','局部重算','安装点'].includes(drawMode)){if(drawMode==='安装点')locate(down);return}
  remember(target);stroke(down)
 }
 function locate([x,y]){for(let [k,n] of [['x',x/c.width],['y',y/c.height]]){el(k).value=(n*100).toFixed(3);el(k).nextElementSibling.value=Number(val(k)).toFixed(1)}redraw()}
 v.onpointermove=e=>{
  let pos=pt(e)
  if(drawMode==='放大镜'&&tab==='cut'){
    let l=el('lens'),sm=canvas(150,150);ctx(sm).drawImage(c,pos[0]-38,pos[1]-38,76,76,0,0,150,150);l.replaceChildren(sm);l.style.display='block'
  }
  if(!down)return
  if(moving){dx+=e.movementX;dy+=e.movementY;transform();return}
  if(drawMode==='安装点'){locate(pos);return}
  if(['框选','智能选旧灯','测量','清除框','局部重算'].includes(drawMode)){
   redraw();let g=ctx(c);g.strokeStyle='#efa322';g.lineWidth=2/(zoom*scaleFit);g.strokeRect(...down,pos[0]-down[0],pos[1]-down[1]);return
  }
  if(!['保留点','排除点','放大镜'].includes(drawMode))stroke(pos)
 }
 v.onpointercancel=v.onlostpointercapture=()=>{if(down){down=null;redraw();finishGesture()}}
 v.onpointerup=e=>{
  if(!down)return
  let [x,y]=pt(e),box=[Math.min(x,down[0]),Math.min(y,down[1]),Math.abs(x-down[0]),Math.abs(y-down[1])].map(Math.round)
  down=null;if(moving)return
  if(drawMode==='清除框'){remember(paint);ctx(paint).fillStyle='white';ctx(paint).fillRect(...box);redraw()}
  if(['保留点','排除点','框选','智能选旧灯','测量','局部重算'].includes(drawMode)){
   gesture=null;guard(()=>regionAction(x,y,box),drawMode)
  }else finishGesture()
 }
 v.onwheel=e=>{e.preventDefault();zoom=Math.min(16,Math.max(.13,zoom*(e.deltaY>0?.88:1.14)));transform()}
}
async function cut(edit=false){return recognize(edit,val('engine')||'自动')}
function cardModal(){
 let c=p.card
 let control=k=>k==='category'?choose('ccategory','类别',[...new Set(['',...Object.keys(db.types),c.category||''])],c.category):k==='anchor'?choose('c'+k,db.fields[k],['','顶装','壁装','落地','台面'],c[k]):field('c'+k,db.fields[k],c[k]||'','text','placeholder="未知"')
 openModal('产品信息卡',note('内部 ID '+p.id.slice(0,10)+' · 非空字段由工厂确认，未知项留空。')+
 grid(...['sku','name','variant','category','anchor','brand','color','material','diameter','watts'].map(control))+
 `<details><summary>结构、尺寸与电气参数</summary>${grid(...Object.keys(db.fields).slice(3,-4).filter(k=>!['category','anchor','color','material','diameter','watts'].includes(k)).map(control))}</details>`+
 field('cpoints','已确认卖点',c.points)+grid(control('english'),control('enpoints'))+
 section('原片与同款参考图',p.sources.map((s,i)=>row(img(s.thumb,'tiny'),choose('view'+i,'视角',views,s.view),choose('kind'+i,'来源',kinds,s.kind),ib('mark:'+i,'check','保存标记'))).join('')+row(choose('refview','新增视角',views,'侧面'),btn('ref','添加同款图片','plus','outline')))+
 p.insights.map((a,i)=>section('模型推测 · '+a.kind,a.kind==='抠图'?row(img(a.thumb,'tiny'),btn('viewQCut:'+i,'查看千问抠图','cut','outline')):a.file?row(img(a.file,'tiny'),btn('use:'+i,'使用此底图','scene','outline')):'<pre>'+esc(a.result)+'</pre>')).join('')+
 btn('savecard','确认并保存资料','check','primary full'))
}
function reviewModal(){
 if(!p?.assets.length){toast('请先上传并确认母版');return}
 openModal('审核清单',note('逐版核对数量、颜色、吊线、贴合、旧灯残影和光影。勾选必交项后，全部通过并选入才能归档。')+
 p.assets.slice().reverse().map(a=>`<div class="review">${img(src().thumb)}<button data-act="version:${a.id}">${img(a.cover||a.file)}</button><div><b>${esc(a.title)} v${a.version} · ${a.state}</b>
 ${a.reason?note(esc(a.reason)):''}
 ${row(btn('need:'+a.id,a.required?'✓ 必交':'设必交','','link'),a.state==='通过'?btn('select:'+a.id,a.selected?'✓ 已入包':'选入','','link'):'',a.state==='旧版'?'':btn('pass:'+a.id,'通过','','link')+btn('reject:'+a.id,'退回','','link'),btn('removeAsset:'+a.id,'删除','','link danger'))}</div></div>`).join('')+
 btn('archive','完成上新并导出 ZIP','down','primary full'))
}
function libraryView(){
 return title('产品库',row(btn('bin','回收站','trash','outline'),btn('new','新建上新','plus','primary')))+row(field('search','搜索款号、品名或品类',lastQuery),choose('filter','项目状态',['全部','草稿','制作中','待审核','已归档'],filter),field('since','起始日期','','date'))+`<div id="list" class="library">${libraryList()}</div>`
}
function libraryList(){
 return db.projects.filter(q=>(filter==='全部'||q.state===filter)&&JSON.stringify([q.card,q.filename,q.batch]).toLowerCase().includes(lastQuery.toLowerCase())&&q.time>=val('since')).map(q=>`<div class="productEntry"><button class="entry" data-act="project:${q.id}">${img(q.thumb)}<b>${esc(q.card.name||q.filename)}</b><p>${esc(q.card.sku||'待补款号')} · ${esc(q.card.variant||'单规格')}</p><small>${q.time.slice(0,10)} · ${q.state}</small></button>${btn('removeProduct:'+q.id,'删除产品','trash','link danger')}</div>`).join('')||note('暂无符合条件的项目')
}
async function removeAsset(id){
 const a=p.assets.find(x=>x.id===id)
 const reviewing=el('dialog').open
 if(!confirm('删除素材「'+a.title+' v'+a.version+'」？\n仅移除此版本，取消它的必交和入包选择。原片、母版和历史归档保留。可在产品库的回收站恢复。'))return
 await update('remove',{aid:id})
 if(aid===id){aid='';layer='';compare=false}
 close();render()
 if(reviewing&&p.assets.length)reviewModal()
 toast('素材已移至回收站')
}
async function removeProduct(id){
 const q=tab==='library'?db.projects.find(x=>x.id===id):p
 const name=[q.card.sku,q.card.name||q.filename||q.sources?.[0].name,q.card.variant].filter(Boolean).join(' · ')
 if(!confirm('删除整个产品「'+name+'」？\n原片、母版、全部素材和归档将一起移至回收站，可在产品库恢复。已下载的文件不受影响。'))return
 await api('remove',{id,rev:q.rev})
 if(localStorage.getItem('pid')===id)localStorage.removeItem('pid')
 if(p?.id===id){
  forgetDrafts();p=null;aid='';layer='';roomFile='';styleFile='';audio='';logo='';mFile='';board=[];opt={};compare=false
 }
 if(activeJob?.pid===id)activeJob=null
 picked.delete(id);el('app').className=''
 db=await api('init')
 if(tab==='library'){$('header').outerHTML=header();el('list').innerHTML=libraryList()}
 else render()
 toast('产品已移至「产品库 → 回收站」')
}
let binRows=[]
async function showBin(){
 binRows=await api('bin')
 openModal('回收站',note(binRows.length?'文件保留在本机。恢复单项素材后，请重新选择是否入包。':'回收站为空')+
 binRows.map((q,i)=>`<div class="binRow">${img(q.preview||q.thumb,'tiny')}<div><b>${q.aid?esc(q.title)+' v'+q.version:'整个产品'}</b><p>${esc([q.card.sku,q.card.name||q.filename,q.card.variant].filter(Boolean).join(' · '))}</p><small>${esc(q.deleted.replace('T',' '))}</small></div>${btn('recover:'+i,'恢复','undo','outline')}</div>`).join(''))
}
async function recoverRemoved(i){
 const {id,rev,aid}=binRows[i]
 const result=await api('recover',{id,rev,aid})
 if(aid&&p?.id===id)p=result
 db=await api('init')
 el('list').innerHTML=libraryList()
 await showBin();toast(aid?'已恢复素材':'已恢复产品')
}
function taskView(){
 let list=db.jobs.filter(j=>!yes('errors')||['失败','暂停'].includes(j.state))
 return title('任务中心',row(check('errors','只看异常',yes('errors')),btn('reload','刷新','history','outline')))+note('本地串行处理 · 完成 '+db.jobs.filter(j=>j.state==='已完成').length+' · 失败 '+db.jobs.filter(j=>j.state==='失败').length+' · 暂停或取消不会撤销已提交的远端费用。')+
 list.map(j=>`<div class="job">${btn('project:'+j.pid,esc(j.title),'folder','link')}<div><b>${esc(j.mode)} · ${j.state}</b>　${esc(j.error||j.stage)}${note(esc((j.notes||[]).join('；'))+' '+j.time+' · 估算 ¥'+j.estimate+' '+esc(j.remote||'')+' '+esc(j.usage?JSON.stringify(j.usage):''))}</div>${j.state==='已完成'?'':row(...(['取消','暂停','失败'].includes(j.state)?['继续']:['暂停','取消']).map(t=>btn('ctl:'+j.id+':'+t,t,'','outline')))}</div>`).join('')||note('暂无任务')
}
function pair(){
 for(let b of batch){
   let matches=table.filter(r=>r.name.toLowerCase()===b.name.toLowerCase()),s=b.name.replace(/\.[^.]+$/,'').split('_')
   let r=matches[0];b.card={sku:s[0],variant:s.length>2?s[1]:'',...r?.card};b.view=r?.view||views.find(v=>s.includes(v))||'正面'
   b.warn=b.error||(matches.length>1?'表格重复':!r?'未匹配表格，需确认':'')
   b.checked=!!r&&!b.warn
 }
 for(let b of batch){
  if(batch.some(a=>a!==b&&a.card.sku===b.card.sku&&a.card.variant===b.card.variant&&(a.view===b.view||a.card.color!==b.card.color))){b.warn='重复款号、视角或颜色冲突';b.checked=false}
 }
}
function batchView(){
 let projects=db.projects.filter(x=>x.batch||picked.has(x.id))
 return title('批量处理',btn('tasks','任务中心','tasks','outline'))+
 row(btn('batchfiles','选择图片','upload','outline'),btn('folder','导入文件夹','folder','outline'),btn('table','导入表格','grid','outline'),...['xlsx','csv'].map(t=>`<a href="/examples/批量导入.${t}" download>${t.toUpperCase()} 模板</a>`))+
 note('按「款号_规格_视角」命名。同款同规格的不同视角会合并，请逐行核对，勾选表示确认表格资料。')+
 table.filter(r=>!batch.some(b=>b.name===r.name)).map(r=>note('缺图 · '+esc(r.name))).join('')+
 batch.map((b,i)=>`<div class="batchrow">${b.thumb?img(b.thumb,'tiny'):''}${check('b'+i,esc(b.name),b.checked)}${field('sku'+i,'款号',b.card.sku)}${field('var'+i,'规格',b.card.variant)}${choose('v'+i,'视角',views,b.view)}<small>${esc(b.warn||b.card.name||'已匹配')} ${esc(b.card.color)}</small></div>`).join('')+
 (batch.length?btn('import','确认所选并建档','check','primary'):'')+
 section('批次工作区',row(choose('recipe','本地配方',[['','自动抠图 + 推荐场景'],...db.recipes.map(r=>[r.id,r.title])]),check('missing','只补缺失场景',true),btn('trial','试跑前 3 款','play','outline'),btn('run','运行所选 · ¥0','batch','primary'))+
 note('每款需单独确认母版，完成后到任务中心继续。可打开项目审核、退回，再分批出包。')+
 row(btn('all','全选批次','','outline'),btn('batchReview','批量审核','tasks','outline'),btn('bulk','导出所选通过项','down','outline'))+
 projects.map(q=>row(check('pick'+q.id,'',picked.has(q.id)),img(q.thumb,'tiny'),btn('project:'+q.id,esc([q.card.sku,q.card.variant,q.card.name].join(' ')),'','link'),note(q.state+' · '+q.batch))).join(''))
}
async function importBatch(){
 let groups={},id=new Date().toLocaleString()
 for(let [i,b] of batch.entries())if(yes('b'+i)&&b.id){
  let card={...b.card,sku:val('sku'+i).trim(),variant:val('var'+i).trim()}
  if(!card.sku)throw Error('请补款号')
  let k=JSON.stringify([card.sku.toLowerCase(),card.variant.toLowerCase()]),v=val('v'+i)
  let g=groups[k]??=[]
  if(g.some(a=>a.view===v||Object.keys(card).some(key=>a.card[key]&&card[key]&&a.card[key]!==card[key])))throw Error('同款视角或参数冲突：'+card.sku)
  g.push({upload:b.id,view:v,card,batch:id})
 }
 for(let g of Object.values(groups)){
  g.sort((a,b)=>views.indexOf(a.view)-views.indexOf(b.view))
  let q=await api('new',g[0])
  for(let ref of g.slice(1))q=await api('reference',{id:q.id,rev:q.rev,...ref})
  picked.add(q.id)
 }
 batch=batch.filter((b,i)=>!yes('b'+i)||!b.id);table=[];edits.delete('batch');db=await api('init');render()
}
function readBoard(){return board.map((s,i)=>({file:val('f'+i),motion:val('motion'+i),seconds:+val('sec'+i)}))}
function videoOpt(){return {seconds:+val('seconds'),shots:readBoard(),brand:yes('brand'),audio,volume:+val('volume'),logo,ratio:val('ratio')}}
function shopOpt(){return {width:+val('width'),ratio:val('ratio'),template:+val('template'),margin:+val('margin'),lang:val('use')==='跨境英文版'?'EN':'CN',use:val('use'),scene:val('scene'),long:yes('long'),pages:$$('[data-page]').map(e=>+e.dataset.page).filter(i=>yes('page'+i)),bg:yes('useBg')?val('bg'):'',line:[+val('left'),+val('right')],logo}}
async function queue(mode,o,token){
 let j=await act('queue',{mode,opt:o,token});activeJob=j;close();jobBanner()
 if(mode==='cloud')localStorage.setItem('cloudJob',j.id)
}
function jobBanner(){
 let b=el('job')||document.createElement('div');b.id='job'
 b.innerHTML=icon('history')+(activeJob.mode==='cloud'?'百炼 · ':'')+esc(activeJob.stage)+btn('tasks','任务中心','','link')
 el('app').append(b)
}
async function poll(){
 if(busy||gesture||(!activeJob&&tab!=='tasks'))return
 try{
  let jobs=await api('jobs');if(busy)return
  if(tab==='tasks'&&JSON.stringify(jobs)!==JSON.stringify(db.jobs)){db.jobs=jobs;el('app').querySelector('article').innerHTML=taskView()}
  let j=jobs.find(q=>q.id===activeJob?.id);if(!j)return
  activeJob=j
  if(['已完成','失败','暂停','取消'].includes(j.state)){
    if(j.state==='已完成'&&p?.id===j.pid&&j.mode==='cloud'&&(el('dialog').open||gesture))return
    if(localStorage.getItem('cloudJob')===j.id)localStorage.removeItem('cloudJob')
    activeJob=null;el('job')?.remove()
    if(j.state==='已完成'&&p?.id===j.pid){
      let q=await act('get')
      if(j.mode==='cloud'&&q.id===p?.id){
       if(busy||gesture||el('dialog').open){activeJob=j;return}
       const count=p.assets.length
       p=q
       const x=p.insights.at(-1)
       if(p.assets.length>count||j.operation==='商品场景'){
        const output=p.assets.findLast(a=>a.params?.cloud===j.operation)||p.assets[count]
        if(output&&!['cut','tasks','library','batch'].includes(tab)){
         aid=output.id;layer='';tab='home';render()
        }
       }else if(x?.kind==='抠图'&&j.operation==='抠图'){
        if(tab==='cut')el('qHistory').innerHTML=qCutHistory()
        if(!['tasks','batch','library'].includes(tab))qCutDialog(p.insights.length-1)
       }else if(tab!=='tasks'&&tab!=='cut'){cardModal()}
       toast('百炼任务完成，结果已保存在当前产品中')
       return
      }
      if(!busy&&q.id===p?.id&&tab!=='cut'&&!el('dialog').open&&tab!=='tasks'){
       let prev=p.assets.length;p=q
       if(p.assets.length>prev){aid=p.assets[prev].id;layer='';tab='home';render()}
       else if(j.mode==='cloud'){render();cardModal()}
      }
    }
    toast(j.error||j.notes?.join('；')||j.stage)
  }else jobBanner()
 }catch{toast('本机服务暂时断开，正在等待恢复')}
}


async function go(k,fresh=false){
 if(!p&&!['library','tasks','batch','home'].includes(k)){toast('请先上传灯具原图，或试用示例');showFile('new',true);return}
 if(['scene','swap','video','shop'].includes(k)&&!p.confirmed){toast('请先确认主体与母版');return}
 if(['library','tasks','batch'].includes(k))db=await api('init')
 if(!fresh&&['scene','swap','cut','video','shop','batch'].includes(k)){
  const key=k==='batch'?'batch':[p.id,master()?.id,k].join('/')
  const draft=edits.get(key)
  if(draft&&(draft.undo.length||draft.redo.length||k==='batch')){
   if(k===tab)return
   tab=k;layer='';compare=false;await restoreEdit(draft.current,true);return
  }
 }
 if(k==='video'){board=await act('board',{seconds:6,scene:asset()?.state==='通过'?aid:''});opt={}}
 if(k==='shop')opt={}
 if(k==='cut'){drawMode='保留点';resetFocus();mFile='';choices=master()?.params?.choices||[];chosenMask=Math.max(0,choices.findIndex(x=>x.name===master()?.params.engine));cutLoaded=master()?.params.engine||''}
 if(k==='scene'||k==='swap'){drawMode=k==='scene'?'安装点':'智能选旧灯';initScene(recommend()[0])}
 if(k==='home')aid=''
 tab=k;layer='';compare=false;render()
}
function settings(){
 let c=db.cloud
 openModal('模型与设置',title('本机工作区','<span class="good">已连接</span>')+note('原片与成品只保存在本机 data 文件夹。抠图、合成、套图和剪辑均可离线使用。')+
 section('阿里云百炼 · 北京',note(c.ready?'已读取本机凭据。可验证密钥并查询模型列表，不产生出图费用。':esc(c.issue||'请先在本机配置百炼密钥。'))+Object.entries(c.models).map(([k,v])=>note(({image:'抠图与场景生图',vision:'识别与质检',video:'动态镜头'})[k]+'　'+esc(v))).join('')+btn('diag','验证密钥与模型','cloud','outline'))+
 section('试用记录','<a href="/examples/试用记录.csv" download>下载工厂试用记录表</a>')+btn('shutdown','停止本机服务','','outline full'))
}
function qCutHistory(){
 const last=p.insights.findLastIndex(a=>a.kind==='抠图')
 return last<0?'':btn('viewQCut:'+last,'查看上次千问抠图','history','link')
}
function qCutDialog(i){
 const a=p.insights[i]
 openModal('千问抠图 · 待核对',grid('<div>原片'+img(src().file,'proofImage')+'</div>','<div>候选'+img(a.file,'proofImage checker')+'</div>')+
 note('已用模型轮廓提取原图像素。请检查细线、镂空与边缘，应用后仍可撤回。')+
 grid(btn('close','暂不使用','','outline'),btn('applyQCut:'+i,'应用到抠图画布','check','primary')))
}
async function applyQCut(i){
 const candidate=p.insights[i]
 if(!candidate||candidate.kind!=='抠图'||candidate.inputs[0]!==src().file)throw Error('请核对原片')
 if(tab==='cut'&&pathNodes.length&&!confirm('还有未完成的路径，是否应用千问候选？'))return
 close()
 if(tab!=='cut'){
  await go('cut');await canvasReady
  historyFinish()
 }
 const step=historyStart('应用千问抠图')
 marks=[];pathNodes=[];focusBox=null;missed=0
 choices=[candidate,...choices.filter(x=>x.file!==candidate.file)]
 drawMode='保留点'
 await chooseMask(0)
 el('wipe').value=0;el('wipe').nextElementSibling.value=0
 paintMode(drawMode)
 historyFinish(step)
 toast('已应用千问候选，核对后请保存新版母版')
}
let cloudRequest
function cloudDialog(kind){
 if(activeJob)throw Error('请等待当前任务完成再提交')
 const c=db.cloud,visual=['抠图','商品场景','空景','修补'].includes(kind)
 if(['商品场景','空景','修补'].includes(kind))readOpt()
 const shot=kind==='商品场景',cut=kind==='抠图'
 const seconds=kind==='动态'?+val('seconds'):1
 const room=(shot||kind==='修补')?roomFile:''
 const style=(kind==='空景'||(shot&&!room))?styleFile:''
 const refs=Number(cut||shot||kind==='修补')+Number(!!style||!!(shot&&room))
 const price=c.prices[kind]
 const cost=price?Math.ceil((price*seconds+(visual?refs*c.imageInput:0))*100-1e-6)/100:null
 const model=c.models[visual?'image':kind==='动态'?'video':'vision']
 const desc={抠图:'当前产品原片副本。千问生成黑白蒙版，本机提取原图并生成透明 PNG，需检查轮廓偏移。',商品场景:'已确认的白底母版副本'+(room?'及当前实拍空间副本':style?'及参考风格图副本':'')+'。模型会重绘产品，请核对灯头、材质与结构。',识别:'主原片副本',质检:'原片、当前候选图副本及已确认资料',动态:'一张审核通过的场景副本',空景:style?'所选风格参考图副本和摄影方案':'仅摄影方案',修补:'标有清除区的原空间副本'}[kind]
 let a=kind==='动态'?approved().find(a=>a.id===val('scene'))||approved().at(-1):asset()
 if(kind==='动态'&&!a)throw Error('请先通过一个场景')
 let prompt=c.prompts[kind]
 if(cut)prompt+=' 产品类别为'+typeKey()+'。'+spec().cut+'。'
 if(shot||kind==='空景'){
  const scene=db.presets[opt.preset]
  if(!room)prompt+=' 场景为'+scene.name+'，'+scene.style+'。'
  if(shot)prompt+=' 品类为'+typeKey()+'，采用'+opt.anchor+'。安装点距左约'+Math.round(opt.x)+'%，距上约'+Math.round(opt.y)+'%，产品占画宽约'+Math.round(opt.size)+'%。'+(room?'图二为指定实拍空间，保持原有视角与陈设。':style?'图二仅作风格参考。':'')
  prompt+=' '+opt.day+'，'+(opt.warm?'暖光':'冷光')+'，'+opt.ratio+'。'
 }
 cloudRequest={cloud:kind,seconds,aid:a?.id,preset:opt.preset,day:opt.day,ratio:opt.ratio,style,room,token:crypto.randomUUID()}
 openModal((visual?'千问':'云端')+kind+' · 发送确认',note(esc(model)+' · 阿里云百炼北京节点')+note('本次发送'+desc)+
 (cut?img(src().thumb,'tiny'):shot?row(img(master().white,'tiny'),room||style?img(room||style,'tiny'):''):'')+
 '<label>提示词<textarea rows="6" id="prompt">'+esc(prompt)+'</textarea></label>'+
 note((visual?'输入 '+refs+' 张 · 输出 1 张':'数量 1'+(kind==='动态'?' · '+seconds+' 秒':''))+' · 估算 '+(cost?'¥'+cost.toFixed(2):'待配置')+'。以实际账单为准，不自动重试。')+
 (c.ready&&cost?field('cap','本次估算上限（元）',cost.toFixed(2),'number','step="0.01" min="0"')+check('consent','同意以上发送范围与本次付费请求')+btn('submitCloud','确认提交一次','cloud','primary full'):note(esc(c.issue||'请先配置密钥及对应模型的价格。'))+btn('settings','查看配置','gear','outline')))
}
function quoteQuick(){
 if(!p.confirmed)throw Error('请先确认主体与母版')
 openModal('一键上新 · 选择摄影方向',note('自动复用当前母版，按 4:5 构图。内置底图本地合成，光感为示意，预计 ¥0。')+
 recommend().map((i,j)=>row(check('rec'+i,'',true),presetButton(i))).join('')+
 note('确认后生成所选场景并进入审核。请核对安装方式与比例。')+btn('direct','按推荐直接做','spark','primary full'))
}
function maskArgs(){
 let d={...readOpt()}
 if(!el('screen'))throw Error('请先上传空间图')
 if(tab==='swap'){d.erase=paint.toDataURL();d.protect=protect.toDataURL()}
 else if(d.tint){
   if(!readLayer(paint))throw Error('请先用涂抹局部画出要调整的墙面')
   d.area=paint.toDataURL()
 }
 return d
}
function readPicks(){return $$('[id^=pick]:checked').map(e=>e.id.slice(4))}
async function click(action){
 let [k,v,t]=action.split(':'),a=asset(),m=master(),d=el('dialog')
 switch(k){
 case 'close':return close()
 case 'removeAsset':return removeAsset(v)
 case 'removeProduct':return removeProduct(v)
 case 'bin':return showBin()
 case 'recover':return recoverRemoved(v)
 case 'hide':el('app').className='';return
 case 'menu':el('app').className='menu';return
 case 'drawer':if(!el('params'))return toast('请先打开上新项目');el('app').className='drawer';return
 case 'new':return showFile('new',true)
 case 'sample':return enter(await api('sample'))
 case 'example':return openModal(db.presets[v].name,exampleRoom(+v)+note('内置场景与示例灯，仅作构图示意。')+btn('sample','试用示例','play','primary full'))
 case 'settings':return settings()
 case 'shutdown':
  if(confirm('停止服务后，需重新运行启动脚本才能使用。确定停止？')){
    await api('shutdown');close();el('app').innerHTML='<article>已停止本机服务。双击「启动灯影AI.cmd」后刷新页面即可继续。</article>'
  }return
 case 'viewQCut':return qCutDialog(+v)
 case 'applyQCut':return applyQCut(+v)
 case 'diag':return toast((await api('diagnose')).message)
 case 'tab':case 'home':case 'tasks':case 'reload':el('app').className='';return go(v||(k==='reload'?tab:k))
 case 'project':return enter(await api('get',{id:v}))
 case 'card':if(p)cardModal();return
 case 'savecard':{
  let card={};for(let key of Object.keys(db.fields))card[key]=val('c'+key)
  const draft=editKey()&&tab!=='batch'?captureEdit():null
   await update('card',{card});close()
   if(draft)await restoreEdit(draft,true)
   else render()
   toast('资料已确认');return}
 case 'ref':case 'style':case 'logo':case 'room':return showFile(k)
 case 'audio':return showFile(k,false,'.mp3,.wav,.m4a')
 case 'mark':await update('mark',{index:v,view:val('view'+v),kind:val('kind'+v)});toast('已保存');return
 case 'compare':case 'work':
  if(!p)return toast('请先上传原图')
  compare=k==='compare'?!compare:false
  if(el('viewport')){
   $('.compare')?.remove()
   if(compare)el('stage').insertAdjacentHTML('afterbegin',`<div class="compare">${img(src().file)}<small>原片</small></div>`)
   $('.toolbar').outerHTML=toolbar();fit()
  }return
 case 'minus':case 'plus':case 'z100':case 'z200':case 'fit':
  if(!p)return toast('上传后可缩放画布')
  zoom=k==='fit'?1:k==='z100'?1/scaleFit:k==='z200'?2/scaleFit:Math.min(18,Math.max(.1,zoom*(k==='plus'?1.24:1/1.24)))
  if(k==='fit')dx=dy=0;transform();return
 case 'big':if(document.fullscreenElement)await document.exitFullscreen();else await el('stage').requestFullscreen();return
 case 'auto':return cut(tab==='cut')
 case 'mode':return paintMode(v)
 case 'undo':case 'redo':return stepHistory(k)
 case 'clear':for(let c of [paint,protect]){remember(c);ctx(c).clearRect(0,0,c.width,c.height)}redraw();return
 case 'soft':{
  remember(paint);let g=ctx(paint);g.save();g.filter='blur(0.85px)';g.globalCompositeOperation='copy';g.drawImage(paint,0,0);g.restore();redraw();return}
 case 'reset':remember(paint);ctx(paint).clearRect(0,0,paint.width,paint.height);ctx(paint).drawImage(baseImage,0,0);redraw();return
 case 'saveMask':return saveCutDraft()
 case 'resumeCut':
  await go('cut');await stepHistory('undo');toast('已撤回到抠图草稿，保存后会新增母版');return
 case 'confirm':await update('confirm');render();toast('母版已确认，可以一键上新');return
 case 'quick':return quoteQuick()
 case 'direct':{
  let picks=recommend().filter(i=>yes('rec'+i))
  if(!picks.length)throw Error('请选择方向')
  return queue('场景',{picks,ratio:'4:5',light:36})}
 case 'preset':close();roomFile='';initScene(+v);tab='scene';drawMode='安装点';render();return
 case 'calibrate':{
  let mm=+(p.card.diameter||p.card.width||p.card.length)
  if(!mm||!+val('refmm'))throw Error('请确认产品直径、宽或长和画面尺度')
  el('size').value=Math.round(mm/+val('refmm')*100);el('size').nextElementSibling.value=val('size');redraw();return}
 case 'compose':close();return queue(tab==='swap'?'换灯':'场景',maskArgs())
 case 'switch':db=await api('init');return openModal('同机位换款',db.projects.map(q=>btn('switchTo:'+q.id,esc(q.card.name||q.filename),'lamp','outline full')).join(''))
 case 'switchTo':{
  let q=await api('get',{id:v});if(!q.confirmed)throw Error('该款尚未确认母版')
  p=q;localStorage.setItem('pid',p.id);aid='';close();fore=await loadImg(master().file);redraw();$('header').outerHTML=header();return}
 case 'use':{
  let x=p.insights[+v];if(!p.confirmed)throw Error('请先确认母版');close()
  tab=x.kind==='修补'?'swap':'scene';roomFile=tab==='swap'?x.room:x.file
  initScene(x.preset??recommend()[0]);drawMode='安装点'
  if(tab==='swap')Object.assign(opt,{patch:x.file,erase:x.erase,protect:x.protect})
  render();return}
 case 'layer':layer=v;render();return
 case 'seek':$('video').currentTime=+v;return $('video').play()
 case 'other':roomFile='';edits.delete([p.id,master().id,'scene'].join('/'));return go('scene',true)
 case 'again':
  if(a.params?.cloud==='商品场景'){
   roomFile=a.params.room||'';styleFile=a.params.style||''
   tab='scene';drawMode='安装点';initScene(a.params.preset??recommend()[0])
   if(a.params.ratio)opt.ratio=a.params.ratio
   render();await canvasReady;cloudDialog('商品场景');el('prompt').value=a.prompt;return
  }
  edits.delete([p.id,m?.id,({场景:'scene',换灯:'swap',套图:'shop',视频:'video'})[a.kind]].join('/'))
  if(a.kind==='母版')return go('cut')
  if(a.kind==='视频'){await go('video');if(a.shots){board=a.shots;opt=a.params;render()}return}
  opt={...a.params};roomFile=opt.room||'';tab=({场景:'scene',换灯:'swap',套图:'shop'})[a.kind]
  if(tab==='shop'&&a.page!=null)opt.pages=[a.page]
  drawMode=tab==='swap'?'清除旧灯':'安装点';render();return
 case 'version':close();aid=v;tab='home';compare=false;layer='';render();return
 case 'save':return download(v)
 case 'review':return reviewModal()
 case 'pass':case 'reject':case 'select':case 'need':case 'fav':{
  let x=p.assets.find(o=>o.id===v),args=({pass:{decision:'通过'},reject:{decision:'退回'},select:{selected:!x.selected},need:{required:!x.required},fav:{favorite:!x.favorite}})[k]
  if(k==='reject'){args.reason=prompt('退回原因，如少灯头、悬空、颜色错误或残影');if(args.reason===null)return}
  await update('review',{aid:v,...args})
  render();if(d.open)reviewModal();return}
 case 'events':return openModal('版本与归档',p.archives.map((a,i)=>btn('save:'+a.file,'第 '+(i+1)+' 版 · '+a.time,'down','outline full')).join('')+p.masters.map(m=>btn('restore:'+m.id,'母版 v'+m.version+' 另存为当前版','history','link')).join('')+p.events.slice().reverse().map(([time,msg])=>note(time+' '+esc(msg))).join(''))
 case 'restore':await update('restore',{mid:v});forgetDrafts();close();return go('home')
 case 'export':
  if(!p)throw Error('请先上传产品')
  return openModal('项目导出',note('正式包只包含勾选通过的版本、产品资料与清单。工程备份另含原片和过程文件。')+btn('review','打开审核清单','tasks','outline full')+btn('partial','下载已通过部分','down','outline full')+btn('backup','下载工程备份','folder','outline full')+btn('archive','完成上新并导出 ZIP','check','primary full'))
 case 'backup':case 'archive':case 'partial':download(await act(k));await update('get');close();render();toast(k==='archive'?'已归档并开始下载':'开始下载');return
 case 'move':{let e=$('[data-page="'+v+'"]');if(e.previousElementSibling)e.parentNode.insertBefore(e,e.previousElementSibling);return}
 case 'up':{
  if(!+v)return
  const fields=values()
  board=readBoard();[board[v-1],board[v]]=[board[v],board[v-1]]
  opt=videoOpt();render();fillValues({scene:fields.scene,volume:fields.volume});return}
 case 'shop':return queue('套图',shopOpt())
 case 'makeVideo':return queue('视频',videoOpt())
 case 'single':{let o=videoOpt();o.shots=[o.shots[v]];o.seconds=o.shots[0].seconds;return queue('视频',o)}
 case 'cloud':return cloudDialog(v)
 case 'submitCloud':{
  let q={...cloudRequest,prompt:val('prompt'),cap:+val('cap'),consent:yes('consent')}
  if(!q.consent||!q.prompt.trim())return toast('请核对提示词并勾选本次付费确认')
  if(q.cloud==='修补'){if(!el('screen'))throw Error('请先选择原空间');q.erase=paint.toDataURL();q.protect=protect.toDataURL()}
  return queue('cloud',q,q.token)}
 case 'recipe':{
  let title=prompt('配方名称');if(!title)return
  let o=tab==='shop'?{steps:['抠图','套图'],shop:{...shopOpt(),scene:''}}:tab==='video'?{steps:['抠图','视频'],video:{...videoOpt(),shots:null,audio:''}}:{...readOpt(),steps:['抠图','场景']}
  await api('recipe',{title,opt:o});toast('已保存，可在批量处理中调用');return}
 case 'batchfiles':case 'folder':return showFile('batch',true,'image/*',k==='folder')
 case 'table':return showFile('table',false,'.csv,.xlsx')
 case 'import':return importBatch()
 case 'all':$$('[id^=pick]').forEach(e=>e.checked=true);picked=new Set(readPicks());return
 case 'run':case 'trial':{
  let ids=readPicks();if(k==='trial')ids=ids.slice(0,3)
  if(!ids.length)throw Error('请勾选要处理的款式')
  if(!confirm('本地处理 '+ids.length+' 款，预计 ¥0。是否继续？'))return
  for(let id of ids)await api('queue',{id,mode:'batch',opt:{...db.recipes.find(r=>r.id===val('recipe'))?.opt,missing:yes('missing')}})
  return go('tasks')}
 case 'batchReview':{
  let ids=readPicks();if(!ids.length)throw Error('请勾选待审核的款式')
  let html=''
  for(let id of ids){
    let q=await api('get',{id})
    html+=title(esc([q.card.sku,q.card.variant,q.card.name].join(' ')))+q.assets.filter(a=>a.state==='待复核'&&!a.hardFail).map(a=>`<div class="review">${img(q.sources[0].thumb)}${img(a.cover||a.file)}${check('qa'+q.id+'_'+a.id,esc(a.title)+' v'+a.version)}${btn('project:'+id,'查看','','link')}</div>`).join('')
  }
  openModal('逐项核对勾选',note('左侧原片，右侧候选。仅对人工检查过的具体版本作出决定。')+html+row(btn('bulkQA:通过','通过并选入','','primary'),btn('bulkQA:退回','退回','','outline')));return}
 case 'bulkQA':{
  let rows=$$('[id^=qa]:checked');if(!rows.length)throw Error('请勾选已核对的素材')
  let reason=v==='退回'?prompt('共同退回原因'):''
  if(reason===null)return
  for(let e of rows){let [id,aid]=e.id.slice(2).split('_'),q=await api('get',{id});await api('review',{id,rev:q.rev,aid,decision:v,reason})}
  close();db=await api('init');render();toast('已处理 '+rows.length+' 个版本');return}
 case 'bulk':if(!readPicks().length)throw Error('请先勾选款式');return download(await api('bulk',{ids:readPicks()}))
 case 'ctl':await api('control',{jid:v,cmd:t});return go('tasks')
 default:return studioAction(k,v,t)
 }
}
document.addEventListener('click',e=>{let b=e.target.closest('[data-act]');if(b)guard(()=>click(b.dataset.act),tab==='cut'&&pathNodes.length&&b.dataset.act.startsWith('mode:')?'放弃勾边路径':actionLabels[b.dataset.act.split(':')[0]])})
document.addEventListener('input',e=>{
 let k=e.target.id
 if(e.target.type==='range'){e.target.nextElementSibling.value=+Number(e.target.value).toFixed(1);brush=+val('brush')||brush;if(el('hard'))hard=+val('hard');if(['cut','swap','scene'].includes(tab))redraw()}
 if(['search','filter','since'].includes(k)){lastQuery=val('search');filter=val('filter');el('list').innerHTML=libraryList()}
})
document.addEventListener('change',e=>guard(async()=>{
 let k=e.target.id
 if(tab==='batch'&&k.startsWith('pick'))picked=new Set(readPicks())
 if(k==='productType'){ 
  const category=val(k),anchor=db.types[category].anchor
  if(p.assets.length&&!confirm('更改品类会使相关成品变为旧版，原归档保留。继续吗？')){el(k).value=typeKey();return}
  await update('card',{card:{...p.card,category,anchor}})
  if(tab==='cut'){el('cutHint').innerHTML=note(spec().cut);toast(spec().cut);return}
  render();return
 }
 if(['ghost','guides','pairs'].includes(k))redraw()
 if(k==='errors')$('article').innerHTML=taskView()
 if(k==='ccategory'&&db.types[val(k)])el('canchor').value=db.types[val(k)].anchor
 if(k==='back'){back=val(k);setBack()}
 if(k==='preset')await click('preset:'+val(k))
 if(k==='ratio'&&tab==='scene'){readOpt();delete opt.area;measure=null;render()}
 if(k==='anchor'){el('ay').value=({顶装:0,壁装:50,落地:100,台面:100})[val(k)];el('ay').nextElementSibling.value=val('ay');let y=({顶装:8,壁装:42,落地:86,台面:71})[val(k)];el('y').value=y;el('y').nextElementSibling.value=y;opt.anchor=val(k);if(el('pairs'))el('pairs').value=0}
 if(['wide','day','warm','anchor','useTint','tint'].includes(k))redraw()
 if(['seconds','scene'].includes(k)&&tab==='video'){
  opt=videoOpt();aid=val('scene');board=await act('board',{seconds:+val('seconds'),scene:aid});render();fillValues({volume:opt.volume})
 }
},fieldLabel(e.target),true))
window.addEventListener('resize',fit)
window.addEventListener('keydown',e=>{if(e.code==='Space'&&!e.target.matches('input,textarea,select'))space=true})
window.addEventListener('keyup',()=>space=false)
function receiveFiles(list){const type=el('captureBox')||['scene','swap'].includes(tab)?'room':tab==='batch'?'batch':'new';guard(()=>files(list,type),fileLabels[type])}
document.addEventListener('dragover',e=>{e.preventDefault();el('stage')?.classList.add('over')})
document.addEventListener('dragleave',()=>el('stage')?.classList.remove('over'))
document.addEventListener('drop',e=>{e.preventDefault();el('stage')?.classList.remove('over');receiveFiles([...e.dataTransfer.files])})
document.addEventListener('paste',e=>{if(e.clipboardData.files.length)receiveFiles([...e.clipboardData.files])})
guard(async()=>{
 db=await api('init');let id=localStorage.getItem('pid')
 if(id&&db.projects.some(q=>q.id===id))p=await api('get',{id})
 activeJob=db.jobs.find(j=>j.id===localStorage.getItem('cloudJob')&&j.pid===p?.id)
 render();setInterval(poll,1400)
})
