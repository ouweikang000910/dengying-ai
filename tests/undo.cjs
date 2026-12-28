const {chromium}=require('playwright'),assert=require('node:assert/strict')
const fs=require('node:fs')
fs.mkdirSync('.testundo',{recursive:true})
;(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true})
 const page=await browser.newPage({viewport:{width:1280,height:800}})
 const errors=[]
 page.on('pageerror',e=>{errors.push(e.message);console.error(e)})
 page.on('console',e=>{if(e.type()==='error'){errors.push(e.text());console.log(e.text())}})
 page.on('dialog',d=>d.accept())
 page.setDefaultTimeout(8500)
 const idle=()=>page.waitForSelector('body:not(.busy)')
 const b=k=>page.locator('[data-act="'+k+'"]').first()
 const act=async k=>{await b(k).click();await idle()}
 const tool=async k=>{await act('tab:'+k);await b('undo').waitFor();assert(await b('redo').isVisible())}
 const select=async(k,v)=>{await page.selectOption('#'+k,v);await idle()}
 const field=async(k,v)=>{await page.fill('#'+k,v);await page.locator('#'+k).press('Tab');await idle()}
 const upload=async(k,files)=>{const file=page.waitForEvent('filechooser');await act(k);await (await file).setFiles(files);await page.waitForTimeout(160);await idle()}
 const draw=async(a,b,c,d)=>{
  const r=await page.locator('#screen').boundingBox()
  await page.mouse.move(r.x+a*r.width,r.y+b*r.height);await page.mouse.down()
  if(c)await page.mouse.move(r.x+c*r.width,r.y+d*r.height,{steps:7})
  await page.mouse.up();await idle()
 }
 const key=async k=>{await page.keyboard.press(k);await idle()}
 const check=async(k,v)=>assert.equal(await page.inputValue('#'+k),v,k)
 // Compare visible pixels and all editable alpha channels, independent of RGB in transparent areas.
 const pixels=()=>page.evaluate(()=>{
   function sum(c,alpha){
    const data=c.getContext('2d').getImageData(0,0,c.width,c.height).data
    let hash=0
    for(let i=alpha?3:0;i<data.length;i+=alpha?4:1)hash=Math.imul(hash,31)+data[i]|0
    return hash
   }
   return [sum(document.querySelector('#screen'),false),sum(paint,true),sum(emit,true),sum(protect,true)]
 })
 const reset=async(before,after)=>{
  await act('undo');assert.deepEqual(await pixels(),before)
  await act('redo');assert.deepEqual(await pixels(),after)
 }
 try{
  await page.goto('http://127.0.0.1:8781/')
  await act('sample')
  await tool('cut');assert(await b('undo').isDisabled())
  await act('mode:去除')
  let a=await pixels()
  await draw(.05,.52,.94,.52)
  let z=await pixels();assert.notDeepEqual(a,z)
  await reset(a,z)
  await key('Control+z');assert.deepEqual(await pixels(),a)
  await key('Control+Shift+z');assert.deepEqual(await pixels(),z)
  await act('mode:发光区');a=await pixels();await draw(.04,.06,.09,.09);await reset(a,await pixels())
  await act('mode:补细线');await draw(.12,.19);await draw(.14,.3)
  await act('undo');assert.equal(await page.evaluate(()=>pathNodes.length),1)
  await key('Control+y');a=await pixels();await act('finishPath');await reset(a,await pixels())
  await act('reset');await act('undo');await act('soft');assert(await b('redo').isDisabled())
  await act('mode:保留点');a=await pixels();await draw(.5,.25);await reset(a,await pixels())
  await page.screenshot({path:'.testundo/undo.png'})
  await act('undo')
  await act('mode:去除')
  a=await pixels();await draw(.04,.46,.95,.46)
  z=await pixels();assert.notDeepEqual(a,z)
  await act('saveMask');await act('resumeCut')
  assert.deepEqual(await pixels(),a)
  await act('redo');assert.deepEqual(await pixels(),z)
  await act('undo');await act('saveMask');await act('confirm')
  console.log('PASS cut / save and resume / mask / light / path / points / shortcuts / branch')
  await tool('scene');assert(await b('undo').isDisabled())
  const x=await page.inputValue('#x')
  await draw(.32,.32,.66,.33);const x2=await page.inputValue('#x')
  await act('undo');await check('x',x);await act('redo');await check('x',x2)
  await key('ArrowRight');assert.notEqual(await page.inputValue('#x'),x2)
  await key('Control+z');await check('x',x2)
  const width=await page.inputValue('#size')
  await page.locator('#size').scrollIntoViewIfNeeded()
  const slider=await page.locator('#size').boundingBox()
  await page.mouse.move(slider.x+slider.width*.4,slider.y+slider.height/2)
  await page.mouse.down();await page.mouse.move(slider.x+slider.width*.75,slider.y+slider.height/2,{steps:8});await page.mouse.up();await idle()
  assert.notEqual(await page.inputValue('#size'),width)
  await act('undo');await check('size',width)
  await select('day','夜景');await act('undo');await check('day','日景');await act('redo')
  await page.check('#useTint');await idle();await act('mode:墙面');await draw(.1,.2,.3,.3)
  a=await pixels();let ratio=await page.inputValue('#ratio')
  await select('ratio','1:1');await act('undo');await check('ratio',ratio);assert.deepEqual(await pixels(),a)
  await select('preset','8');await act('undo');await check('day','夜景');assert.deepEqual(await pixels(),a)
  await act('redo');await check('preset','8')
  await act('photo');await upload('room','tests/space.png')
  await check('ratio','原幅');await act('undo');await check('preset','8');await act('redo');await check('ratio','原幅')
  console.log('PASS scene / position / keyboard / lighting / ratio / local tint / preset / room')
  await act('replaceHere')
  await act('mode:清除框');await draw(.24,.09,.5,.39)
  await act('mode:保护前景');await draw(.55,.45,.57,.48)
  a=await pixels();await act('clear');z=await pixels()
  assert.notEqual(z[1],a[1]);assert.notEqual(z[3],a[3])
  await reset(a,z);await act('undo')
  await act('mode:智能选旧灯');a=await pixels();await draw(.25,.03,.76,.53);await reset(a,await pixels())
  z=await pixels();await tool('scene');await check('ratio','原幅')
  await tool('swap');assert.deepEqual(await pixels(),z)
  console.log('PASS swap / paired mask clear / smart selection / resume')
  await tool('video');await select('motion0','定版')
  await field('sec0','4');await act('undo');await check('sec0','2');await act('redo');await check('sec0','4')
  await act('up:1');await act('undo');await check('motion0','定版');await check('sec0','4')
  await select('seconds','10');await act('undo');await check('seconds','6');await check('sec0','4')
  console.log('PASS video / order / duration / motion')
  await tool('shop');await page.uncheck('#page2');await idle()
  await act('move:1');await act('undo');assert.equal(await page.locator('[data-page]').first().getAttribute('data-page'),'0')
  await act('undo');assert(await page.isChecked('#page2'))
  await select('template','2');await act('undo');await check('template','0')
  console.log('PASS shop / pages / template')
  await tool('batch');await upload('batchfiles',['web/lamp.png','tests/space.png'])
  await page.waitForSelector('#b0');await page.fill('#sku0','UNDO-123')
  await act('undo');await check('sku0','lamp')
  await act('undo');assert.equal(await page.locator('#b0').count(),0)
  await act('redo');await act('redo');await check('sku0','UNDO-123')
  assert.deepEqual(errors,[])
  console.log('PASS batch / upload / text / redo')
 }catch(e){console.error(e,await page.locator('#toast').innerText());await page.screenshot({path:'.testundo/error.png'});process.exitCode=1}
 finally{await browser.close()}
})()
