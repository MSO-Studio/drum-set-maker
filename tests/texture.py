"""Controlled paired timbre tests and incremental analysis of legacy cached WAVs."""
from array import array
from io import BytesIO
import math
from pathlib import Path
import shutil
import wave
from playwright.sync_api import sync_playwright


def sine():
    out = BytesIO()
    with wave.open(out, 'wb') as f:
        f.setparams((1, 2, 24000, 0, 'NONE', ''))
        f.writeframes(array('h', (int(20500*math.sin(math.tau*72*i/24000)*math.exp(-i/3200))
                                 for i in range(7200))).tobytes())
    return list(out.getvalue())


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=shutil.which('chromium'))
    page = browser.new_page()
    page.set_default_timeout(15000)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    html = Path(__file__).resolve().parents[1] / 'index.html'
    page.route('http://localhost/index.html', lambda route: route.fulfill(path=html))
    page.goto('http://localhost/index.html')
    page.wait_for_function('!busy')
    comparisons = page.evaluate("""async()=>{
 // A candidate with matching body pitch but the wrong beater/resonance
 // competes with an independently generated sample of the target timbre.
 function sound(slot,kind,alt,seed,base,scale=1){
  let prev=0
  return Float32Array.from({length:14400},(_,i)=>{
   const t=i/rate,sine=f=>Math.sin(t*f*Math.PI*2)
   seed=seed*16807%2147483647
   const noise=(seed/2147483647-.5)*2,hp=(noise-prev)*.8
   prev=noise
   const body=slot===0?sine(base)+.25*sine(base*2):.65*sine(base)+.2*sine(base*2.2)+.18*hp
   let attack=.14*hp*Math.exp(-t*240)
   let tail=body
   if(kind==='attack')attack+=1.2*(alt?hp:sine(630))*Math.exp(-t*280)
   if(kind==='tail'){
    const amount=Math.max(0,Math.min(1,(t-.09)/.012))
    tail=(1-amount)*body+amount*(alt?hp:sine(slot ? .82*base : base))
   }
   return scale*(attack+tail*Math.exp(-t*8))
  })
 }
 $('mode').value='range'
 const sums=[]
 for(const [slot,kind] of [[0,'attack'],[0,'tail'],[1,'attack'],[1,'tail']]){
  let old=0,now=0
  for(const alt of [true,false])for(const seed of [83,25,48]){
   const base=slot?185:63
   const x=sound(slot,kind,alt,seed,base)
   const wrong=sound(slot,kind,!alt,seed+1,base,.67)
   const better=sound(slot,kind,alt,seed+2,base*1.044,.47)
   library=[]
   for(const [name,data] of [['wrong',wrong],['better',better]]){
    const file={name:names[slot]+'_'+name+'.wav',data}
    const f=await analyzeFile(file)
    if(!f)throw Error(file.name+' was excluded')
    library.push({...f,file,path:name})
   }
   setReference({name:'Reference.wav',data:x},x)
   $('matchMode').value='classic'
   assignRange(slot,{start:0,end:.6})
   const best=()=>results[slot][0]?.b.path==='better'
   old+=best()
   $('matchMode').value='texture';rank(slot)
   now+=best()
  }
  sums.push([slot,kind,old,now])
 }
 return sums
}
""")
    for slot, kind, old, new in comparisons:
        assert new == 6 and new > old, (slot, kind, old, new)
    print('Paired synthetic comparisons (slot, change, classic, texture)', comparisons)
    # Trim leading silence for analysis only. A later hit outside the manually
    # assigned selection must never supply a missing decay frame.
    assert page.evaluate("""()=>{
      const data=new Float32Array(24000)
      data.set(testHit(1,0).subarray(0,2400),720)
      data.fill(.9,3120)
      setReference({name:'test',data},data)
      assignRange(1,{start:0,end:.13})
      const h=manual[1],t=referenceTexture(h)
      return h.trimmed&&h.start===0&&h.onset===.03&&t[0]&&t[1]&&t[2]&&!t[3]&&!t[4]
    }""")
    # Simulate old feature rows with no time slices. Keep real directory
    # handles, file reads, decoding and IndexedDB transactions in this test.
    page.evaluate("""async bytes=>{
      const handle=await (await navigator.storage.getDirectory()).getDirectoryHandle('Drums',{create:true})
      const records=[]
      let data
      for(let i=0;i<66;i++){
        const name='Kick'+i+'.wav'
        const f=await handle.getFileHandle(name,{create:true})
        const w=await f.createWritable()
        await w.write(new Uint8Array(bytes));await w.close()
        const file=await f.getFile()
        if(!data){data=await analyzeFile(file);delete data.texture}
        records.push({rootId:'legacy',path:'Drums/'+name,version:1,data,
                      size:file.size,lastModified:file.lastModified})
      }
      await transaction('readwrite',(s,f)=>{
        s.put([{id:'legacy',handle,enabled:true,label:handle.name}],'roots')
        for(const r of records)f.put(r)
      })
    }""", sine())
    page.add_init_script("""window.reads=0
      const read=Blob.prototype.arrayBuffer
      Blob.prototype.arrayBuffer=function(){reads++;return read.call(this)}
      window.assignKick=()=>{
        const data=Float32Array.from({length:7200},(_,i)=>Math.sin(2*Math.PI*72*i/24000)*Math.exp(-i/3200))
        setReference({name:'Kick.wav',data},data)
        assignRange(0,{start:0,end:.3})
      }
    """)
    page.reload()
    page.wait_for_function('!busy && library.length===66')
    assert page.evaluate('reads===0')
    page.evaluate("""()=>{
      const h=roots[0].handle
      h.queryPermission=async ()=>'prompt'
      h.requestPermission=async ()=>{throw Error('automatic permission request')}
      assignKick()
    }""")
    page.wait_for_function('textureJobs[0].blocked && !textureJobs[0].running')
    assert page.evaluate('reads===0 && results[0].length===1')
    page.evaluate('delete roots[0].handle.requestPermission')
    page.get_by_role('button', name='許可して比較').click()
    page.wait_for_function('!textureJobs[0].running')
    assert page.evaluate('reads===64 && library.filter(b=>b.texture).length===64')
    page.evaluate("delete roots[0].handle.queryPermission")
    page.reload()
    page.wait_for_function('!busy && library.length===66')
    page.evaluate('assignKick()')
    assert page.evaluate("reads===0 && library.filter(b=>b.texture).length===64")
    page.get_by_role('button', name='さらに比較').click()
    page.wait_for_function('!textureJobs[0].running')
    assert page.evaluate('reads===2 && library.every(b=>b.texture)')
    # A delayed read must not overwrite the results after a mode change.
    page.evaluate("""()=>{
      const saved=decode
      window.waitRead=new Promise(resolve=>window.resumeRead=resolve)
      decode=async f=>{window.readStarted=true;await waitRead;return saved(f)}
      for(const b of library)delete b.texture
      assignKick()
    }""")
    page.wait_for_function('window.readStarted')
    page.select_option('#matchMode', 'classic')
    page.evaluate('resumeRead()')
    page.wait_for_function('reads>=5')
    assert page.evaluate("!textureJobs[0] && !results[0][0].frames")
    assert not errors, errors
    browser.close()
    print('Texture and incremental cache OK')
