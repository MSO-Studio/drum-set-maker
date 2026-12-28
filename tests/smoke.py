"""Run with Python 3, Playwright and Chromium. Generates temporary WAV fixtures."""
import math
import shutil
import tempfile
import wave
from array import array
from pathlib import Path
from playwright.sync_api import sync_playwright


def hit(path, freq):
    with wave.open(str(path), 'wb') as f:
        f.setparams((1, 2, 44100, 0, 'NONE', ''))
        frames = array('h', (int(25000 * math.sin(i*freq*math.tau/44100)
                                 * math.exp(-i/4800)) for i in range(22050)))
        f.writeframes(frames.tobytes())


with sync_playwright() as p, tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    samples = root / 'kit' / 'nested'
    samples.mkdir(parents=True)
    hit(root / 'source.wav', 70)
    hit(samples / 'Kick1.wav', 70)
    hit(samples / 'Kick2.wav', 90)
    (samples / 'bad.wav').write_bytes(b'bad')
    browser = p.chromium.launch(executable_path=shutil.which('chromium'))
    page = browser.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.set_default_timeout(5000)
    page.set_content((Path(__file__).resolve().parents[1] / 'index.html').read_text())
    page.click('#demo')
    page.wait_for_function('results.every(r=>r.length===3)')
    assert page.evaluate('hits.map(h=>h.cat)') == list(range(6))
    page.select_option('#hit', '1')
    page.select_option('#category', '2')
    assert page.evaluate('active[2].start===1 && !active[1]')
    page.set_input_files('#dir', root / 'kit')
    page.wait_for_function('library.length===2')
    data = page.evaluate_handle("""bytes=>{
      const d=new DataTransfer()
      d.items.add(new File([new Uint8Array(bytes)],'source.wav',{type:'audio/wav'}))
      return d
    }""", list((root / 'source.wav').read_bytes()))
    page.dispatch_event('body', 'drop', {'dataTransfer': data})
    page.wait_for_function("ref.name==='source.wav'")
    assert page.locator('.path').first.inner_text() == 'Kick1.wav'
    page.locator('nav button').nth(1).click()
    assert page.locator('.path').first.inner_text() == 'Kick2.wav'
    for i in range(3):
        page.locator('.actions button').nth(i).click()
        page.wait_for_function('playing!==null')
    page.click('#stop')
    # Use real browser directory handles and IndexedDB, substituting only the OS picker.
    html = Path(__file__).resolve().parents[1] / 'index.html'
    page.route('http://localhost/index.html', lambda route: route.fulfill(path=html))
    page.add_init_script("""window.showDirectoryPicker=async options=>{
      if(options.mode!=='read')throw Error('unexpected write permission')
      return (await navigator.storage.getDirectory()).getDirectoryHandle('kit')
    }
    window.reads=0
    const read=Blob.prototype.arrayBuffer
    Blob.prototype.arrayBuffer=function(){window.reads++;return read.call(this)}
    """)
    page.goto('http://localhost/index.html')
    page.evaluate("""async bytes=>{
      const dir=await navigator.storage.getDirectory()
      const kit=await dir.getDirectoryHandle('kit',{create:true})
      const sub=await kit.getDirectoryHandle('nested',{create:true})
      window.put=async (name,bytes)=>{
        const f=await sub.getFileHandle(name,{create:true})
        const w=await f.createWritable()
        await w.write(new Uint8Array(bytes))
        await w.close()
      }
      await put('Kick.wav',bytes)
      await put('bad.wav',[1])
      await put('ignore.txt',[2])
    }""", list((samples / 'Kick1.wav').read_bytes()))
    page.click('#folder')
    page.wait_for_function('!busy')
    assert page.evaluate('library.map(b=>b.path)') == ['kit/nested/Kick.wav']
    assert page.evaluate('reads') == 2
    page.reload()
    page.wait_for_function('!busy && library.length===1')
    assert page.evaluate('reads') == 0
    page.evaluate("""async bytes=>{
      const root=await navigator.storage.getDirectory()
      const kit=await root.getDirectoryHandle('kit')
      const sub=await kit.getDirectoryHandle('nested')
      await sub.removeEntry('bad.wav')
      for(const name of ['Kick.wav','Kick2.wav']){
        const f=await sub.getFileHandle(name,{create:true})
        const w=await f.createWritable()
        await w.write(new Uint8Array(bytes))
        await w.close()
      }
    }""", list((samples / 'Kick2.wav').read_bytes()))
    page.click('#refresh')
    page.wait_for_function('!busy')
    assert page.evaluate('reads===2 && library.length===2 && library.every(b=>b.peak>80)')
    assert page.evaluate("transaction('readonly',(_,f)=>f.count())") == 2
    page.evaluate("""async ()=>{
      const sub=await rootHandle.getDirectoryHandle('nested')
      await sub.removeEntry('Kick.wav')
      await sub.removeEntry('Kick2.wav')
    }""")
    page.click('#refresh')
    page.wait_for_function('!busy')
    assert page.evaluate('library.length===0')
    assert page.evaluate("transaction('readonly',(_,f)=>f.count())") == 0
    page.once('dialog', lambda dialog: dialog.accept())
    page.click('#forget')
    page.wait_for_function('!busy')
    page.reload()
    page.wait_for_function('!busy')
    assert page.evaluate('!rootHandle')
    assert not errors, errors
    browser.close()
    print('OK')
