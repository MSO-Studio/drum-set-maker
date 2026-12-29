"""Verify real WAVs from the Windows integration test. Pass its output folder."""
import sys
import shutil
import wave
from array import array
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(sys.argv[1]).resolve()
files = sorted(root.rglob("*.wav"))
assert len(files) == 4, files
peaks = {}
for file in files:
    with wave.open(str(file)) as f:
        assert (f.getnchannels(), f.getframerate(), f.getsampwidth()) == (2, 44100, 2)
        samples = array("h", f.readframes(f.getnframes()))
        peaks[file.name[5:13]] = max(samples)
assert peaks['036_V064'] < peaks['036_V112']

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=shutil.which("chromium"))
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(6000)
    page.set_content((Path(__file__).resolve().parents[1] / "index.html").read_text())
    page.set_input_files('#dir', root)
    page.wait_for_function('library.length===4 && !busy')
    page.select_option('#kits', 'DSM Test / テスト Kit')
    assert page.evaluate("captureInfo('DSM_N255_V011_C01_G__Fake__Kit.wav')===null")
    assert page.evaluate("captureInfo('DSM_N000_V127_C16_A__Battery 3__Kit.wav').key==='C-2'")
    for i, note in [(0, 36), (1, 38)]:
        source = next(f for f in files if f'N{note:03}_V112' in f.name)
        page.set_input_files('#file', source)
        page.wait_for_function("name=>ref?.name===name", arg=source.name)
        page.evaluate('i=>assignRange(i,{start:0,end:ref.duration})',i)
        card = page.locator("article").nth(i)
        assert card.locator(".path").inner_text() == 'DSM Test / テスト Kit'
        assert f'({note})' in card.locator(".capture").inner_text()
        assert 'Vel' in card.locator(".capture").inner_text()
        card.locator('.actions button').nth(1).click()
        page.wait_for_function("playing!==null")
        page.click('#stop')
    # A second kit and a plain file can contain identical samples. Filtering
    # must run before deduplication, including on restored index entries.
    page.evaluate("""()=>{
      const b=library.find(s=>s.capture.note===38&&s.capture.velocity===112)
      const copy=name=>({...b, file:{cached:true,name},path:name,capture:undefined,slot:undefined})
      library.unshift(copy('Snare.wav'),copy('DSM_N038_V100_C10_A__Second__Kit B.wav'))
      rankAll()
    }""")
    assert card.locator(".path").inner_text() == 'DSM Test / テスト Kit'
    page.select_option('#kits', 'Second / Kit B')
    assert card.locator(".path").inner_text() == 'Second / Kit B'
    assert 'Ch 10' in card.locator(".capture").inner_text()
    page.select_option('#kits', '*')
    assert page.evaluate("results.flat().every(m=>m.b.capture)")
    page.select_option('#kits', '')
    assert card.locator(".path").inner_text() == 'Snare.wav'
    assert card.locator(".capture").count() == 0
    assert not errors, errors
    browser.close()
print("HTML import OK")
