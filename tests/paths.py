"""Exercise path management, v1 cache migration and real browser directory handles."""
from array import array
from io import BytesIO
import math
from pathlib import Path
import shutil
import wave
from playwright.sync_api import sync_playwright


def hit(hz):
    out = BytesIO()
    with wave.open(out, 'wb') as f:
        f.setparams((1, 2, 24000, 0, 'NONE', ''))
        f.writeframes(array('h', (int(22000*math.sin(math.tau*hz*i/24000)*math.exp(-i/4000))
                                 for i in range(9600))).tobytes())
    return list(out.getvalue())


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=shutil.which('chromium'))
    page = browser.new_page(viewport={'width': 1280, 'height': 800})
    page.set_default_timeout(12000)
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    html = Path(__file__).resolve().parents[1] / 'index.html'
    page.route("http://localhost/*", lambda route: route.fulfill(path=html))
    page.add_init_script("""window.reads=0
        const read=Blob.prototype.arrayBuffer
        Blob.prototype.arrayBuffer=function(){reads++;return read.call(this)}
        window.dir=async path=>{
          let dir=await navigator.storage.getDirectory()
          for(const part of path.split('/'))dir=await dir.getDirectoryHandle(part,{create:true})
          return dir
        }
        window.put=async (path,bytes,name='Kick.wav')=>{
          const folder=await dir(path)
          const file=await folder.getFileHandle(name,{create:true})
          const writer=await file.createWritable()
          await writer.write(new Uint8Array(bytes))
          await writer.close()
          return file.getFile()
        }
        window.showDirectoryPicker=async options=>{
          await new Promise(r=>setTimeout(r,60))
          if(options.mode!=='read')throw Error('not read-only')
          return dir(window.choice)
        }
    """)

    def idle():
        page.wait_for_function("!busy")

    def click(selector):
        page.click(selector)
        idle()

    # Reproduce the v1 format, including two different disks with the same basename.
    page.goto('http://localhost/seed.html')
    idle()
    page.evaluate("""async bytes=>{
      const entries=[]
      for(const [i,path] of ['A/Drums','B/Drums'].entries()){
        const file=await put(path,bytes[i])
        entries.push({handle:await dir(path),row:{path:'Drums/Kick.wav',size:file.size,
          lastModified:file.lastModified,data:await analyzeFile(file),version:1}})
      }
      await new Promise((resolve,reject)=>{
        const req=indexedDB.open('DrumSetMaker:/multi.html',1)
        req.onupgradeneeded=()=>{
          const s=req.result.createObjectStore('settings')
          const f=req.result.createObjectStore('features',{keyPath:'path'})
          s.put(entries[0].handle,'root');f.put(entries[0].row)
          s.put([{key:'archive-1',handle:entries[1].handle}],'archives')
          s.put([entries[1].row],'archive-1')
        }
        req.onsuccess=()=>{req.result.close();resolve()}
        req.onerror=()=>reject(req.error)
      })
    }""", [hit(54), hit(108)])
    page.goto('http://localhost/multi.html')
    idle()
    assert page.evaluate("reads===0 && library.length===1 && roots.length===2")
    assert page.evaluate("roots.map(r=>[r.label,r.enabled])") == [['Drums', True], ['Drums (2)', False]]
    assert page.evaluate("transaction('readonly',(_,f)=>f.count())") == 2
    click('#manage')
    rows = page.locator('.pathRow')
    assert rows.count() == 2
    rows.nth(1).locator('input').click()
    idle()
    assert page.evaluate("reads===0 && library.length===2 && library[0].peak<70 && library[1].peak>90")
    assert page.evaluate("Promise.all(library.map(b=>resolveSample(b.file).then(f=>f.name)))") == ['Kick.wav']*2
    page.once('dialog', lambda d: d.accept('SSD B'))
    rows.nth(1).locator('.rename').click()
    idle()

    # Add a third folder. Never read the first two files again.
    page.evaluate("async bytes=>{choice='Battery';await put(choice,bytes,'DSM_N036_V100_C01_G__Battery 3__Test Kit.wav')}", hit(72))
    click('#addPath')
    assert page.evaluate("reads===1 && roots.length===3 && library.length===3")
    click('#addPath')
    assert page.evaluate("reads===1 && roots.length===3")
    assert page.locator('#kits').is_visible()
    page.evaluate("""async ()=>{
      const f=await resolveSample(library[1].file)
      setReference(f,await decode(f))
      assignRange(0,{start:0,end:ref.duration})
    }""")
    assert page.locator("article .sourcePath").first.inner_text() == 'SSD B'
    rows.nth(2).locator('input').click()
    idle()
    assert not page.locator('#kits').is_visible()
    assert page.evaluate("library.length===2 && manual[0]!==null")
    page.reload()
    idle()
    assert page.evaluate("reads===0 && library.length===2 && roots[1].label==='SSD B' && !roots[2].enabled")
    # Disabled paths don't participate in an all-path refresh. A changed single
    # file is reanalysed. An inaccessible drive doesn't prevent the next update.
    page.evaluate("""async bytes=>{
      await put('Battery',bytes)
      await put('B/Drums',bytes,'Kick2.wav')
      roots[0].handle.requestPermission=async ()=>'denied'
    }""", hit(80))
    click('#refresh')
    assert page.evaluate("reads===1 && library.length===3 && !!roots[0].error")
    assert 'Drums' in page.inner_text('#status')
    page.evaluate("delete roots[0].handle.requestPermission")
    click('#manage')
    rows.nth(2).locator('input').click()
    idle()
    assert page.evaluate("reads===1 && library.length===4")
    rows.nth(2).locator('.update').click()
    idle()
    assert page.evaluate("reads===2 && library.length===5")
    # Selecting a parent as well must not double count the contained child.
    page.evaluate("window.choice='A'")
    click('#addPath')
    assert page.evaluate("reads===2 && roots.length===4 && library.length===5")
    rows.first.locator('input').click()
    idle()
    assert page.evaluate("library.length===5")
    page.once('dialog', lambda d: d.accept())
    rows.nth(3).locator('.remove').click()
    idle()
    assert page.evaluate("roots.length===3 && library.length===4")
    assert page.evaluate("transaction('readonly',(_,f)=>f.count())") == 5
    page.reload()
    idle()
    assert page.evaluate("reads===0 && library.length===4 && !roots[0].enabled")
    # Removing a registration never deletes audio. Re-adding an inactive root
    # reuses the cache and toggles it on without registering it twice.
    page.evaluate("window.choice='A/Drums'")
    click('#folder')
    assert page.evaluate("reads===0 && roots.length===3 && library.length===5")
    assert page.evaluate("dir('A/Drums').then(d=>d.getFileHandle('Kick.wav')).then(f=>f.name)") == 'Kick.wav'
    # Interrupt processing on purpose after changing just one library.
    page.evaluate("""async bytes=>{
      await put('A/Drums',bytes,'Extra.wav')
      const analyze=analyzeFile
      analyzeFile=async f=>{
        $('cancel').click()
        analyzeFile=analyze
        return analyze(f)
      }
    }""", hit(92))
    click('#refresh')
    assert page.evaluate("roots[0].incomplete && library.length===6")
    page.reload()
    idle()
    assert page.evaluate("reads===0 && roots[0].incomplete && library.length===6")
    click('#refresh')
    assert page.evaluate("reads===0 && !roots[0].incomplete && library.length===6")
    # One desktop strip, a scrollable manager and no horizontal overflow.
    assert page.locator('#library').bounding_box()['height'] < 85
    click('#manage')
    for width in [1280, 860, 390]:
        page.set_viewport_size({'width': width, 'height': 760})
        assert page.evaluate("['paths','pathList','library'].every(id=>$(id).clientWidth>=$(id).scrollWidth)")
    page.keyboard.press('Escape')
    assert not page.locator('#paths').is_visible()
    assert not errors, errors
    browser.close()
    print('Search paths OK')
