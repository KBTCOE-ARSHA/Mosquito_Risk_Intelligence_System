/* Characterization only. Called by scripts/audit_probe.py against disposable loopback server. */
const {chromium}=require('playwright'), http=require('http'), assert=require('assert')
const port=Number(process.argv[2]), host='127.0.0.1', base='http://'+host+':'+port
const log=(...a)=>console.log('AUDIT',...a), sleep=ms=>new Promise(r=>setTimeout(r,ms))
const prompts=['Hello','What can ARSHA do?','How can I prevent mosquito breeding?','What are the symptoms of dengue?','Explain mosquito control.','List available demo hotspots.','Which of those has the highest risk?','How many official hotspots are in Nashik today?','What is photosynthesis?','डेंगू से कैसे बचें?','डेंग्यूपासून बचाव कसा करावा?']
async function main(){
 const browser=await chromium.launch({channel:'chrome',headless:true})
 const proxy=http.createServer((req,res)=>{
   let path=req.url
   if(path.startsWith('/arsha/')) path=path.slice(6)
   else if(proxy.prefix || (proxy.split && path==='/ask')) return res.writeHead(404).end()
   if(proxy.stall && path==='/ask'){
     res.writeHead(200,{'content-type':'application/json'});res.write('{')
     proxy.release=()=>res.end('"answer":"done"}');return
   }
   const up=http.request({host,port,path,method:req.method,headers:req.headers},r=>{
     res.writeHead(r.statusCode,r.headers);r.pipe(res)
   })
   up.on('error',()=>res.writeHead(502).end());req.pipe(up)
 })
 await new Promise(r=>proxy.listen(0,host,r))
 const origin='http://'+host+':'+proxy.address().port
 try{
 const p=await browser.newPage({viewport:{width:1440,height:960}})
 p.setDefaultTimeout(12000)
 let errors=0
 p.on('pageerror',e=>log('pageerror',e.name,e.stack?.match(/app.js[^:]*:\d+/)?.[0]))
 p.on('console',m=>{if(m.type()==='error')errors++})
 await p.route('**/*',r=>[origin,base].includes(new URL(r.request().url()).origin)?r.continue():r.abort())
 const input=p.locator('#questionInput'), last=p.locator('#chatStream .formatted-answer').last()
 async function submit(q,click=false){
   await input.fill(q)
   if(click)await p.click('#sendBtn')
   else await input.press('Enter')
 }
 async function done(){
   await p.waitForFunction(()=>!document.querySelector('#questionInput').disabled)
   assert.equal(await p.locator('.typing-indicator').count(),0)
 }
 async function ask(i){
   const response=p.waitForResponse(r=>r.url().endsWith('/ask'),{timeout:90000})
   await submit(prompts[i],i%2===1)
   const r=await response,d=await r.json().catch(()=>({}))
   await done()
   const t=await last.innerText()
   log('Q',i+1,r.status(),r.headers()['content-type'],r.request().postDataJSON().question===prompts[i],
       d.capability||'-',d.metadata?.route||'-',!!d.context_used,!!d.conversation_reset,
       !!t.trim()&&await last.isVisible(),/demo|synthetic/i.test(await p.locator('#chatStream .msg-row').last().innerText()),
       /photosynthesis/i.test(t),!!r.request().postDataJSON().conversation_id)
 }
 await p.goto(base+'/ui')
 for(let i=0;i<prompts.length;i++)await ask(i)
 await p.reload();log('restored',await p.locator('#chatStream .formatted-answer').count())
 await input.fill('test');await input.press('Enter');await sleep(300)
 log('reloadSent',await input.inputValue()==='')
 await p.evaluate(()=>localStorage.clear())
 await p.goto(origin+'/ui');await ask(1)
 await p.evaluate(()=>localStorage.clear())
 proxy.prefix=true;await p.goto(origin+'/arsha/ui')
 log('prefix',await p.evaluate(()=>[document.styleSheets.length,!!document.querySelector('#askForm').onsubmit,document.querySelectorAll('.conv-item').length].join(',')))
 proxy.prefix=false;proxy.split=true;await p.goto(origin+'/ui');await submit('test')
 await done();log('split404',/404/.test(await last.innerText()));proxy.split=false
 const good={answer:'**visible** <i>text</i>',sources:[],metadata:{}}
 let response
 await p.route('**/ask',async r=>{
   const [name,status,body,delay]=response
   if(delay)await sleep(delay)
   if(!status)return r.abort(name)
   return r.fulfill({status,contentType:name==='html'?'text/html':'application/json',
    body:typeof body==='string'?body:JSON.stringify(body)})
 })
 const cases=[['ok',200,good],['object',200,{}],['empty',200,{answer:''}],['html',200,'<html>proxy</html>'],
 ['204',204,''],...[400,401,403,404,422,429,500,502,503,504].map(n=>[String(n),n,{detail:n===422?[{msg:'required'}]:'error '+n}]),
 ['bad',200,'{'],['delayed',200,good,500],['connectionreset'],['internetdisconnected']]
 for(response of cases){
   await submit('test');await done()
   const t=await last.textContent()
   const kind=!t.trim()?'blank':t.includes('[object Object]')?'object':t.includes('Network connection')?'network':t.includes('Unable')?'error':t.includes('visible')?'ok':'other'
   log(response[0],kind,await last.isVisible(),await last.locator('strong').count(),await last.locator('i').count())
 }
 response=cases[0];await p.getByText('Retry query',{exact:true}).last().click();await done()
 log('retry', (await last.textContent()).includes('visible'))
 response=['switch',200,good,700];await submit('test')
 await p.locator('#newChatBtn').evaluate(b=>b.click());await done();log('new',await p.locator('#chatStream .formatted-answer').count())
 await p.locator('.conv-item').nth(1).evaluate(b=>b.click())
 log('switch',await p.locator('#chatStream .msg-row').last().getAttribute('class'))
 await p.unroute('**/ask')
 await p.evaluate(()=>localStorage.clear())
 proxy.stall=true;await p.goto(origin+'/ui')
 await p.clock.install()
 const stalledHeaders=p.waitForResponse('**/ask')
 await submit('test');await stalledHeaders
 await p.clock.fastForward(61000)
 await done();log('body61',await input.isDisabled());proxy.release()
 log('released',await input.isEnabled(),'consoleErrors',errors)
 await p.addInitScript(()=>Object.defineProperty(window,'localStorage',{get(){throw new DOMException('blocked','SecurityError')}}))
 await p.reload();log('blocked',await p.locator('.conv-item').count())
 }finally{await browser.close();proxy.close()}
}
main().catch(e=>{log('browser-failure',e.name,e.stack.match(/deployment_browser.cjs:\d+/g)?.join(','));process.exit(1)})
