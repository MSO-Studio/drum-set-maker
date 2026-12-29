"""Browser regression tests for the range editor, drag/drop and shortlist."""
import shutil
from pathlib import Path

from playwright.sync_api import sync_playwright


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=shutil.which('chromium'))
    page = browser.new_page(viewport={'width': 1440, 'height': 990})
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.set_default_timeout(6000)
    html = Path(__file__).resolve().parents[1] / 'index.html'
    page.route('http://localhost/index.html', lambda route: route.fulfill(path=html))
    page.goto('http://localhost/index.html')
    page.click('#demo')
    page.wait_for_function('library.length===36 && !busy')
    assert page.evaluate('manualMode() && !selection && !results.some(r=>r.length)')
    assert page.locator('#library').bounding_box()['y'] < page.locator('#wave').bounding_box()['y']
    wave = page.locator('#wave').bounding_box()
    assert wave['width'] > 1440 * .9
    y = wave['y'] + wave['height'] / 2

    def x(fraction):
        return wave['x'] + fraction * wave['width']

    def draw(start, end):
        page.mouse.move(x(start), y)
        page.mouse.down()
        page.mouse.move(x(end), y, steps=6)
        page.mouse.up()

    cards = page.locator('article')
    # Reverse drag and fine adjustment of the right boundary.
    draw(1.5/12, .97/12)
    assert page.evaluate('Math.abs(selection.start-.97)<.002 && Math.abs(selection.end-1.5)<.002')
    draw(1.5/12, 1.4/12)
    assert page.evaluate('Math.abs(selection.start-.97)<.002 && Math.abs(selection.end-1.4)<.002')
    first = page.evaluate('selection')
    page.click('#listen')
    page.wait_for_function('playing!==null')
    page.click('#stop')
    page.locator('#region').drag_to(cards.nth(1))
    assert page.evaluate('results[1][0].b.path==="Snare_6.wav" && !manual[0]')
    assert page.evaluate('manual[1].start===selection.start && manual[1].end===selection.end')
    # Reusing the range in a second card must not move the first assignment.
    page.locator('#carry').drag_to(cards.nth(0))
    assert page.evaluate('manual[0].slot===0 && manual[0].cat===0 && manual[1].slot===1')
    page.keyboard.press('h')
    page.keyboard.press('Shift+h')
    assert page.evaluate('span===3 && viewStart===0')
    page.keyboard.press('g')
    assert page.evaluate('span===6')
    page.mouse.move(x(.5), y)
    page.mouse.wheel(0, -100)
    page.wait_for_function('span===4')
    assert page.evaluate('Math.abs(viewStart-1)<.01')
    assert page.evaluate('selection') == first
    # Pan using the overview, select a different hit in the zoomed window.
    bar = page.locator('#overview').bounding_box()
    page.mouse.click(x(.75), bar['y'] + 10)
    page.wait_for_function('Math.abs(viewStart-7)<.02')
    draw(.24, .47)
    assert page.evaluate('Math.abs(selection.start-7.96)<.02')
    page.locator('#carry').drag_to(cards.nth(0))
    assert page.evaluate('manual[0].start===selection.start && manual[1].start<1')
    page.keyboard.press('Escape')
    assert page.evaluate('!selection && manual[1].start<1')
    cards.nth(1).locator('.rangeLink').click()
    assert page.evaluate('selection') == first
    assert page.locator('#region').is_visible()
    page.click('#fit')
    assert page.evaluate('viewStart===0 && span===12')
    page.select_option('#mode', 'auto')
    assert page.evaluate('manual[1].start') == first['start']
    assert cards.nth(1).locator('.rangeLink').is_visible()
    page.get_by_role('button', name='Snare の手動指定を外す').click()
    assert page.evaluate('!manual[1] && active[1].stem')
    page.select_option('#mode', 'range')
    assert page.evaluate('!active[1] && !results[1].length')
    page.click('#demo')
    page.wait_for_function('!busy && !manual.length')
    # A large bin must be limited by similarity, near-duplicate removal and a hard cap.
    counts = page.evaluate("""()=>{
      const b=library.find(b=>b.file.name==='Snare_6.wav')
      const unrelated=library.find(b=>b.file.name==='Kick_6.wav')
      library=Array.from({length:800},(_,j)=>({...b,path:'copy'+j}))
      assignRange(1,{start:1,end:1.5})
      const duplicates=results[1].length
      library.forEach((b,j)=>b.attack=j*.007)
      rank(1)
      const varied=results[1].length
      library=[{...unrelated,cat:1,slot:1}]
      rank(1)
      return [duplicates,varied,results[1].length]
    }""")
    assert counts == [1, 12, 0], counts
    assert not errors, errors
    browser.close()
    print('Editor OK')
