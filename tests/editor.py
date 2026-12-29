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
    # Observe actual Web Audio offsets and scheduled durations.
    page.evaluate("""()=>{
      const proto=AudioBufferSourceNode.prototype
      const start=proto.start,stop=proto.stop
      window.plays=[]
      proto.start=function(t,offset){
        this.event={t,offset}
        plays.push(this.event)
        return start.apply(this,arguments)
      }
      proto.stop=function(t){
        if(t!==undefined)this.event.duration=t-this.event.t
        return stop.apply(this,arguments)
      }
    }""")
    assert page.is_disabled('#listen')
    page.mouse.click(x(3.3/12), y)
    assert page.evaluate('!selection && Math.abs(cursorTime-3.3)<.002')
    assert page.is_visible('#cursor')
    page.mouse.dblclick(x(4.25/12), y)
    assert page.evaluate('selection?.start===4 && selection.end===5'), page.evaluate('selection')
    page.mouse.click(x(4.5/12), y)
    assert page.evaluate('selection.start===4 && Math.abs(cursorTime-4.5)<.002')
    page.mouse.click(x(2.5/12), y)
    assert page.evaluate('selection.start===4 && Math.abs(cursorTime-2.5)<.002')
    page.click('#listen')
    page.wait_for_function('plays.length===1')
    assert page.evaluate('plays[0].offset===4 && Math.abs(plays[0].duration-1)<.001')
    page.keyboard.down('l')
    page.keyboard.down('l')
    page.keyboard.up('l')
    assert page.get_attribute('#rangeOnly', 'aria-pressed') == 'false'
    page.click('#listen')
    page.wait_for_function('plays.length===2')
    assert page.evaluate('Math.abs(plays[1].offset-2.5)<.002 && Math.abs(plays[1].duration-9.5)<.002')
    page.click('#stop')
    page.click('#rangeOnly')
    assert page.evaluate('rangeOnly && selection.start===4')
    page.keyboard.press('g')
    assert page.evaluate('viewStart>0 && span===6')
    page.mouse.click(x(.5), y)
    assert page.evaluate('Math.abs(cursorTime-4.5)<.002 && selection.start===4')
    page.click('#toStart')
    assert page.evaluate('cursorTime===0 && viewStart===0 && span===6 && selection.start===4')
    page.keyboard.press('h')
    page.keyboard.press('Escape')
    page.keyboard.press('Shift+l')
    assert page.is_enabled('#listen')
    page.click('#listen')
    page.wait_for_function('plays.length===3')
    assert page.evaluate('plays[2].offset===0 && Math.abs(plays[2].duration-12)<.001')
    page.click('#stop')
    page.click('#rangeOnly')
    assert page.is_disabled('#listen')
    # Space suppresses browser scroll and the previously focused button.
    page.evaluate('document.activeElement.blur()')
    before = page.evaluate('scrollY')
    page.keyboard.press('Space')
    page.wait_for_timeout(350)
    assert page.evaluate('scrollY') == before
    assert page.evaluate("!playing && $('status').textContent.includes('範囲 OFF')")
    page.click('#rangeOnly')
    page.keyboard.down('Space')
    page.keyboard.down('Space')
    page.keyboard.up('Space')
    page.wait_for_function('playing!==null')
    assert page.evaluate('!rangeOnly && Math.abs(plays.at(-1).duration-12)<.001')
    page.keyboard.press('Space')
    assert page.evaluate('!playing && !pendingPlayback')
    page.click('#rangeOnly')
    page.evaluate('showRange({start:2,end:2.12})')
    page.keyboard.press('Space')
    page.wait_for_function('playing!==null')
    assert page.evaluate('plays.at(-1).offset===2 && Math.abs(plays.at(-1).duration-.12)<.001')
    page.wait_for_function('playing===null')
    page.keyboard.press('Space')
    page.wait_for_function('playing!==null')
    page.keyboard.press('Space')
    page.keyboard.press('Escape')
    # A second press during loading must cancel even a delayed audio request.
    page.evaluate("""()=>{
      window.delayRead=new Promise(resolve=>window.finishRead=resolve)
      play({arrayBuffer:()=>delayRead})
    }""")
    page.wait_for_function('pendingPlayback')
    page.keyboard.press('Space')
    assert page.evaluate('!pendingPlayback && !playing')
    page.evaluate("finishRead(new ArrayBuffer(0))")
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
    page.keyboard.press('g')
    page.keyboard.press('Shift+g')
    assert page.evaluate('span===3 && viewStart===0')
    page.keyboard.press('h')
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
    # Mask high-frequency spill and a competing snare without rereading the library.
    page.evaluate("""()=>{
      const kick=testHit(0,0),snare=testHit(1,0)
      const data=kick.map((v,i)=>v+snare[i]*4)
      setReference({name:'mix.wav',data},data)
      assignRange(0,{start:0,end:1})
    }""")
    kick = cards.first
    assert kick.locator('.path').inner_text() == 'Kick_6.wav'
    assert page.evaluate('results[0][0].score>80')
    kick.get_by_text('▶ 低域試聴').click()
    page.wait_for_function('playing!==null')
    page.keyboard.press('Space')
    assert page.evaluate('!playing')
    kick.get_by_text('低域比較 ON').click()
    assert page.evaluate('!focusKick && !results[0].length')
    kick.get_by_text('低域比較 OFF').click()
    assert kick.locator('.path').inner_text() == 'Kick_6.wav'
    kick.locator('.actions button').nth(1).click()
    page.wait_for_function('playing!==null')
    page.keyboard.press('Space')
    assert page.evaluate('!playing')
    page.evaluate("""()=>{
      const data=testHit(3,0)
      setReference({name:'hat.wav',data},data)
      assignRange(0,{start:0,end:1})
    }""")
    assert '低域不足' in kick.inner_text()
    page.click('#demo')
    page.wait_for_function('library.length===36 && !busy')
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
