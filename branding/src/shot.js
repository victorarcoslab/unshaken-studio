const {chromium}=require('playwright');const fs=require('fs');const path=require('path');
(async()=>{const b=await chromium.launch();const pg=await b.newPage();
for(const [n,w,h] of JSON.parse(fs.readFileSync('jobs.json'))){await pg.setViewportSize({width:w,height:h});
await pg.goto('file://'+path.resolve(n+'.html'));await pg.waitForTimeout(400);await pg.screenshot({path:'../'+n+'.png'});}
await b.close();console.log('png ok')})();
