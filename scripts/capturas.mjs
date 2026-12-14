/** Capturas com dados sintéticos em SQLite temporário. Nunca abre o banco da Mesa. */
import { spawn } from 'node:child_process'
import { createInterface } from 'node:readline'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'
import { mkdirSync } from 'node:fs'
import assert from 'node:assert/strict'

const root = fileURLToPath(new URL('../', import.meta.url))
process.chdir(root)
const { chromium } = createRequire(new URL('../web/package.json', import.meta.url))('@playwright/test')
const out = 'docs/testing/screenshots'
mkdirSync(out, {recursive:true})
const runner = spawn('.venv/bin/python', ['-B','scripts/browser-test.py'], {stdio:['pipe','pipe','inherit']})
const lines = createInterface({input:runner.stdout})[Symbol.asyncIterator]()
const browser = await chromium.launch({channel:'chrome'})
const errors=[]
try {
 const page = await browser.newPage({viewport:{width:1500,height:960},locale:'pt-BR',reducedMotion:'reduce'})
 await page.addInitScript(() => localStorage.setItem('moki.splash', 'off'))
 page.setDefaultTimeout(12000)
 page.on('pageerror',err=>errors.push(err.message))
 page.on('console',msg=>{if(msg.type()==='error')errors.push(msg.text().replace(/#token=\S+/g,''))})
 const url=(await lines.next()).value
 const base=url.split('#')[0]
 const ai=process.argv.includes('--ia-local')
 await page.route('**/*',route=>route.request().url().startsWith(base)?route.continue():route.abort())
 await page.goto(url)
 const button = name=>page.getByRole('button',{name,exact:true}).first()
 const shot=async name=>{
   await page.evaluate(()=>document.fonts.ready)
   await page.waitForTimeout(420)
   if(await button('Dispensar').isVisible())await button('Dispensar').click()
   await page.waitForTimeout(100)
   const overflow=await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth)
   assert.ok(overflow<=1,name+' overflow '+overflow)
   await page.screenshot({path:out+'/'+name+'.png',animations:'disabled'})
   console.log('Captura',name)
 }
 await button('Nova missão').waitFor()
 await shot('01-inicio')
 await page.setViewportSize({width:390,height:844})
 await shot('01-inicio-celular')
 await page.setViewportSize({width:1500,height:960})
 // Base fictícia da suíte (somente com MOKI_TEST_SEED=1; a interface não oferece exemplo).
 const pid = await page.evaluate(async()=>{
   const r=await fetch('/moki/api/demo',{method:'POST',credentials:'same-origin',headers:{'X-Moki':'1','Content-Type':'application/json'},body:'{}'})
   return (await r.json()).id
 })
 await page.goto(base+'#/project/'+pid+'/overview')
 const goto=async (tab,item='')=>{
   await page.goto(base+'#/project/'+pid+'/'+tab+(item?'/'+item:''))
   await page.waitForTimeout(350)
 }
 const workspace=async()=>await page.evaluate(async id=>(await fetch('/moki/api/projects/'+id)).json(),pid)
 const wait=async (oid,tries=80)=>{
   for(let i=0;i<tries;i++){
     const current=await workspace()
     const op=current.operations.find(o=>!oid||o.id===oid)
     if(op?.status==='completed'&&current.reports.some(r=>r.operation_id===op.id)) return current
     if(op?.status==='failed') throw Error('Falha na operação: '+op.error)
     await page.waitForTimeout(450)
   }
   const {operations,reports}=await workspace()
   console.error(operations.map(o=>[o.id,o.status,o.error]),reports.map(r=>r.operation_id))
   throw Error('O relatório não ficou disponível.')
 }
 const w=await workspace()
 assert.equal(w.documents.length,3)
 await goto('operations',w.operations[0].id)
 await shot('02-operacao')
 await page.waitForFunction(async id=>(await (await fetch('/moki/api/projects/'+id)).json()).operations[0].steps[1].status==='completed',pid)
 await button('Pausar').click()
 await button('Retomar').waitFor()
 await button('Início').click()
 const queue=page.getByRole('region',{name:'Operações em aberto'})
 await queue.getByText('Pausada').waitFor()
 await shot('02-fila')
 await page.setViewportSize({width:390,height:844})
 await button('Abrir menu').waitFor()
 await shot('02-fila-celular')
 await queue.getByRole('button').click()
 await button('Retomar').waitFor()
 await page.setViewportSize({width:1500,height:960})
 await button('Início').waitFor()
 await button('Retomar').click()
 await wait(null)
 await goto('overview')
 if(ai){
   const box=page.getByLabel('Mensagem para o Moki')
   await page.getByLabel('Modelo de IA',{exact:true}).selectOption('local')
   await box.fill('Quem financia o Projeto Horizonte? Responda em uma frase curta e cite o nome do arquivo.')
   await button('Enviar mensagem').click()
   await page.locator('.chat-history .message').last().getByText(/Fundação Lume/i).waitFor({timeout:60000})
 }
 await shot('03-projeto')
 if(ai) {
   await page.locator('.context-sources button').filter({hasText:'boletim.txt'}).first().click()
   await page.locator('dialog .preview mark').first().waitFor()
   await shot('03-trecho')
   await page.keyboard.press('Escape')
 }
 for(const [tab,name] of [['evidence','04-evidencias'],['graph','05-grafo'],['files','06-arquivos']]){
   await goto(tab)
   if(tab==='graph')await page.locator('.network-canvas canvas').first().waitFor({state:'attached'})
   await shot(name)
   if(tab==='evidence'){
     await page.getByRole('button',{name:/Datas a conciliar/}).click()
     await shot('04-divergencia')
     await page.keyboard.press('Escape')
   }
 }
 await goto('operations')
 await button('Nova operação').click()
 const dialog=page.getByRole('dialog').last()
 await dialog.getByRole('button',{name:'Auditoria defensiva'}).click()
 await dialog.getByRole('checkbox',{name:/headers.json/}).check()
 await dialog.getByLabel('Objetivo').fill('Conferir o perfil HTTPS do laboratório')
 await dialog.getByRole('textbox',{name:'Critério de sucesso',exact:true}).fill('Revisar os quatro controles declarados no arquivo.')
 await dialog.getByText(/Tenho autorização/).click()
 await shot('07-laboratorio')
 await dialog.getByRole('button',{name:'Iniciar operação'}).click()
 await page.waitForFunction(async id=>(await (await fetch('/moki/api/projects/'+id)).json()).operations.length===2,pid)
 const audit=(await workspace()).operations[0]
 assert.equal(audit.kind,'security')
 const completed=await wait(audit.id)
 const report=completed.reports.find(r=>r.operation_id===audit.id)
 assert.ok(report)
 await goto('reports',report.id)
 await shot('08-relatorio')
 if(ai){
   await goto('operations')
   await button('Nova operação').click()
   for(const name of [/boletim.txt/,/ata.md/]) await dialog.getByRole('checkbox',{name}).check()
   await dialog.getByLabel('Objetivo').fill('Qual a divergência nas datas da coleta?')
   await dialog.getByRole('textbox',{name:'Critério de sucesso',exact:true}).fill('Comparar boletim e ata')
   await dialog.getByRole('checkbox',{name:/Síntese com IA local/}).check()
   await dialog.getByRole('checkbox',{name:/Revisão crítica/}).check()
   await shot('08-plano-ia')
   await dialog.getByRole('button',{name:'Iniciar operação'}).click()
   await page.waitForFunction(async id=>(await (await fetch('/moki/api/projects/'+id)).json()).operations.length===3,pid)
   const local=(await workspace()).operations[0]
   const done=await wait(local.id,820)
   const final=done.operations.find(o=>o.id===local.id)
   const analysis=done.reports.find(r=>r.operation_id===local.id)
   assert.ok(final.steps.every(s=>s.status==='completed'))
   assert.ok(analysis.content.includes('Revisão crítica com IA local'))
   await goto('operations',local.id)
   await shot('08-resultado-ia')
   await goto('reports',analysis.id)
   await shot('08-relatorio-ia')
   const usage=await page.evaluate(async()=>(await (await fetch('/moki/api/state')).json()).budget)
   assert.equal(usage.calls,3)
   assert.equal(usage.spent + usage.reserved,0)
   console.log('Inferência local validada,',usage.calls,'execuções,',usage.input_tokens,'tokens de entrada,',usage.output_tokens,'de saída.')
 }
 await goto('context')
 await shot('08-contexto')
 await page.locator('footer').getByRole('button',{name:'Atividade'}).click()
 await shot('08-atividade')
 await page.locator('footer').getByRole('button',{name:'Atividade'}).click()
 await button('Usar tema claro').click()
 await goto('overview')
 await shot('08-tema-claro')
 await button('Usar tema escuro').click()
 await page.goto(base+'#/tools')
 await shot('09-ferramentas')
 await page.goto(base+'#/usage')
 await shot('10-recursos')
 for(const width of [390,320,768,1120]){
   await page.setViewportSize({width,height:width===320?700:844})
   await page.goto(base+'#/home')
   if(width===390)await shot('11-celular')
   for(const tab of ['overview','operations','graph','reports','evidence','files','context']){
     await goto(tab)
     const overflow=await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth)
     assert.ok(overflow<=1,width+' '+tab+' overflow '+overflow)
     if(width===390&&['overview','graph','evidence'].includes(tab))await shot('12-celular-'+tab)
   }
   if(width===390&&ai){
     await button('Conversar com o Moki').click()
     await shot('12-celular-chat')
     await button('Recolher conversa').click()
   }
 }
 assert.deepEqual(errors,[])
 console.log('Conferência visual sem erro de página ou overflow global.')
} finally {
 await browser.close()
 runner.stdin.end()
}
