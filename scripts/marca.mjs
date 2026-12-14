import { readFileSync, mkdirSync } from 'node:fs'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'
const root = fileURLToPath(new URL('../', import.meta.url))
process.chdir(root)
const {chromium} = createRequire(new URL('../web/package.json', import.meta.url))('@playwright/test')
const dir='web/public/brand'
const svg=name=>readFileSync(dir+'/'+name+'.svg','utf8')
const geist=readFileSync('web/node_modules/@fontsource-variable/geist/files/geist-latin-wght-normal.woff2').toString('base64')
const browser=await chromium.launch({channel:'chrome'})
try {
 const page=await browser.newPage({viewport:{width:1200,height:540}})
 mkdirSync('assets/brand',{recursive:true})
 await page.setContent(`<style>
 @font-face{font-family:Geist;src:url(data:font/woff2;base64,${geist})}
 *{margin:0;box-sizing:border-box}body{font-family:Geist;background:#151715;color:#ecf0e4}
 .icon{background:#d7f03a;border-radius:23%;overflow:hidden}
 .icon svg{transform:translateY(4%) scale(1.02);width:100%}
 .logo{display:flex;align-items:center;font-size:128px;letter-spacing:-5px;font-weight:780;gap:22px;line-height:1.2}
 .logo svg{width:138px}.lime{color:#d7f03a}
 section{display:flex;flex-direction:column;align-items:start;justify-content:center}
 main{display:flex;width:1200px;height:540px;align-items:center;justify-content:space-between;padding:80px}
 aside{display:flex;align-items:end;gap:0;background:#d7f03a;border-radius:24px;padding:46px 26px}
 aside svg:nth-child(1){width:163px}aside svg:nth-child(2){width:167px}aside svg:nth-child(3){width:126px}
 p{margin:12px 0 0 165px;font-weight:500;font-size:28px;letter-spacing:-1px}
 </style><main><section><div class="logo">${svg('face')}<div>moki<span class="lime">.</span></div></div><p>Stay curious.</p></section>
 <aside>${svg('body')}${svg('search')}${svg('happy')}</aside></main><div class="icon">${svg('face')}</div>`)
 await page.evaluate(()=>document.fonts.ready)
 await page.locator('main').screenshot({path:'assets/brand/identidade.png'})
 await page.locator('.logo').screenshot({path:'assets/brand/wordmark.png'})
 for(const size of [192,512]){
   await page.locator('.icon').evaluate((el,s)=>{el.style.width=el.style.height=s+'px'},size)
   await page.locator('.icon').screenshot({path:dir+'/icon-'+size+'.png',omitBackground:true})
 }
} finally {await browser.close()}
