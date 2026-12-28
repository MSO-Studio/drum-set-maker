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
    assert not errors, errors
    browser.close()
    print('OK')
