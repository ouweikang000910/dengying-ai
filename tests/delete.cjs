const {chromium}=require('playwright')
const assert=require('node:assert/strict')
;(async()=>{
 const b=await chromium.launch({channel:'msedge',headless:true})
 const page=await b.newPage({viewport:{width:1280,height:800}})
 const errors=[]
 page.on('pageerror',e=>errors.push(e.message))
 page.on('console',m=>{if(m.type()==='error')errors.push(m.text())})
 let accept=true
 page.on('dialog',d=>accept?d.accept():d.dismiss())
 const click=async selector=>{
  await page.locator(selector).first().click()
  await page.waitForSelector('body:not(.busy)')
 }
 const act=k=>click('[data-act="'+k+'"]')
 const count=()=>page.locator('.frame').count()
 const asset='footer [data-act^="removeAsset:"]'
 const product='[data-act^="removeProduct:"]'
 page.setDefaultTimeout(12000)
 try{
  await page.goto('http://127.0.0.1:8783/')
  await act('sample');await act('confirm');await act('quick');await act('direct')
  await page.waitForSelector(asset)
  const total=await count()
  assert(total>5)
  accept=false;await click(asset);assert.equal(await count(),total)
  accept=true;await click(asset);assert.equal(await count(),total-1)
  await page.reload();await page.waitForSelector('#screen');assert.equal(await count(),total-1)
  await act('review');await click('dialog [data-act^="removeAsset:"]');await act('close')
  assert.equal(await count(),total-2)
  await act('tab:library');await act('bin');assert.equal(await page.locator('.binRow').count(),2)
  await act('recover:0');await act('recover:0');await act('close')
  await click(product);assert.equal(await page.locator('.entry').count(),0)
  await page.reload();await page.waitForSelector('#drop')
  await page.setViewportSize({width:390,height:844})
  await act('menu');await act('tab:library');await act('bin');await act('recover:0');await act('close')
  await click('.entry');await page.waitForSelector('#screen')
  assert.equal(await count(),total)
  await act('drawer');await click(product);await page.waitForSelector('#drop')
  assert.deepEqual(errors,[])
  console.log('PASS cancel / remove asset / reload / review / restore / library / mobile restore & remove product')
 }catch(e){console.error(e,errors);await page.screenshot({path:'.testdelete/error.png'});process.exitCode=1}
 finally{await b.close()}
})()
