import {test,expect} from '@playwright/test';
import fs from 'node:fs';
const report=JSON.parse(fs.readFileSync(new URL('../../examples/pipeline/report.json',import.meta.url),'utf8'));
const quality=JSON.parse(fs.readFileSync(new URL('../../examples/pipeline/quality.json',import.meta.url),'utf8'));
const outline=JSON.parse(fs.readFileSync(new URL('../../examples/pipeline/outline.json',import.meta.url),'utf8'));
const pid='project-'+'a'.repeat(32), token='test-token-'+ 'a'.repeat(32);

test('metadata requires credentials and demo is clearly labelled',async({page})=>{
 await page.goto('/');
 await expect(page.getByRole('heading',{name:'Identitas laporan'})).toBeVisible();
 await page.screenshot({path:'test-results/desktop-form.png',fullPage:true});
 await page.getByRole('button',{name:'Lihat contoh draf'}).click();
 await expect(page.getByText(/CONTOH SINTETIS/)).toBeVisible();
 await expect(page.getByRole('button',{name:'Siapkan DOCX & PDF'})).toBeDisabled();
 await expect(page.getByRole('heading',{name:report.metadata.title})).toBeVisible();
 expect(await page.evaluate(()=>localStorage.getItem('academic-token'))).toBeNull();
});

test('mobile form and preview do not overflow',async({page})=>{
 await page.setViewportSize({width:390,height:844});await page.goto('/');
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 await page.getByRole('button',{name:'Lihat contoh draf'}).click();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 await page.screenshot({path:'test-results/mobile-preview.png',fullPage:true});
});

test('save, approve, write, export and authenticated download',async({page})=>{
 let p={id:pid,metadata:report.metadata,options:report.options,preset:{},materials:[],outline:null,outline_revision:0,outline_hash:null,approval:null,jobs:{},state:'empty',report:null,quality:null};
 let approved=0;let downloadAuth='';
 await page.route('**/api/**',async route=>{
  const req=route.request(),path=new URL(req.url()).pathname.replace('/api',''),method=req.method();
  expect(req.headers().authorization).toBe('Bearer '+token);
  const send=(data,status=200)=>route.fulfill({status,json:data});
  if(path==='/projects'&&method==='POST'){Object.assign(p,req.postDataJSON());return send(p,201);}
  if(path.endsWith('/materials')){p.materials=[{id:'m1',filename:'catatan.txt',size:40,chunks:[{id:'e1',locator:'paragraf 1',text:'Data sampel yang diberikan.'}],warnings:[]}];p.state='extracted';return send(p,201);}
  if(path.endsWith('/plan')){p.outline=structuredClone(outline);p.outline.sections.forEach(s=>s.evidence_ids=['e1']);p.outline_revision=1;p.outline_hash='hash1';p.state='planned';p.jobs.plan={id:'plan',action:'plan',status:'completed'};return send(p.jobs.plan,202);}
  if(path.endsWith('/outline')&&method==='PUT'){p.outline=req.postDataJSON().outline;p.outline_revision++;p.outline_hash='hash2';p.approval=null;return send(p);}
  if(path.endsWith('/approve')){expect(req.postDataJSON()).toEqual({outline_revision:2,outline_hash:'hash2'});approved++;p.approval={revision:2,hash:'hash2'};return send(p);}
  if(path.endsWith('/write')){expect(approved).toBe(1);p.report=structuredClone(report);p.report.sections[0].blocks[0].inlines=[{type:'text',text:'<script>window.injected=true</script>'}];p.quality=quality;p.state='completed';p.jobs.write={id:'write',action:'write',status:'completed'};return send(p.jobs.write,202);}
  if(path.endsWith('/export')){p.jobs.export={id:'export',action:'export',status:'completed',outline_hash:'hash2',files:['laporan.pdf','laporan.docx','source.zip']};return send(p.jobs.export,202);}
  if(path.endsWith('/exports/export/laporan.pdf')){downloadAuth=req.headers().authorization;return route.fulfill({contentType:'application/pdf',body:'%PDF-1.4\n%%EOF'});}
  if(path===`/projects/${pid}`)return send(p);
  return send({detail:'Unexpected route '+path},404);
 });
 await page.goto('/');await page.getByText('Koneksi layanan',{exact:false}).first().click();await page.getByLabel('Token akses').fill(token);
 const labels={'Judul laporan':'Laporan uji','Mata kuliah':'Algoritma','Nama lengkap':'Contoh','NIM':'00001','Dosen pengampu':'Dosen','Program studi':'Informatika','Fakultas':'Teknik','Universitas':'Contoh'};
 for(const [label,value]of Object.entries(labels))await page.getByLabel(label,{exact:true}).fill(value);
 await page.getByRole('button',{name:'Simpan & lanjutkan'}).click();
 await page.getByLabel('Atau tempel teks materi').fill('Data sampel yang diberikan.');await page.getByRole('button',{name:'Tambahkan catatan'}).click();
 await expect(page.getByText('catatan.txt',{exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Susun outline'}).click();
 await page.getByLabel('Judul bagian 1',{exact:true}).fill('Pendahuluan revisi');
 await expect(page.getByRole('button',{name:'Setujui & tulis draf'})).toBeDisabled();
 await expect(page.getByLabel(/Saya telah meninjau outline/)).toBeDisabled();
 await page.getByRole('button',{name:'Simpan perubahan outline'}).click();
 await page.getByLabel(/Saya telah meninjau outline revisi 2/).check();await page.getByRole('button',{name:'Setujui & tulis draf'}).click();
 await expect(page.getByText('<script>window.injected=true</script>',{exact:true})).toBeVisible();expect(await page.evaluate(()=>window.injected)).toBeUndefined();
 await page.getByRole('button',{name:'Siapkan DOCX & PDF'}).click();
 const download=page.waitForEvent('download');await page.getByRole('button',{name:'↓ laporan.pdf',exact:true}).click();expect((await download).suggestedFilename()).toBe('laporan.pdf');expect(downloadAuth).toBe('Bearer '+token);
 expect(await page.evaluate(()=>Object.values(localStorage).includes('test-token-'+'a'.repeat(32)))).toBe(false);
});

test('API error is shown without losing entered metadata',async({page})=>{
 await page.goto('/');await page.getByText('Koneksi layanan',{exact:false}).first().click();await page.getByLabel('Token akses').fill(token);
 await page.getByLabel('ID proyek untuk melanjutkan').fill(pid);
 await page.route('**/api/**',route=>route.fulfill({status:401,json:{detail:'Token tidak berlaku'}}));
 await page.getByRole('button',{name:'Buka proyek'}).click();await expect(page.getByRole('alert')).toContainText('Token tidak berlaku');
 await expect(page.getByRole('heading',{name:'Identitas laporan'})).toBeVisible();
});
