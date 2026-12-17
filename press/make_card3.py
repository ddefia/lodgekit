import re, sys, random
site = open(sys.argv[1]).read(); out = sys.argv[2]
mark = re.search(r'<symbol id="mark" viewBox="0 0 40 40">(.*?)</symbol>', site, re.S).group(1)
random.seed(7)
# dark skyline: buildings with unlit windows, one warm window
b = []; x = 0
while x < 1600:
    w = random.choice([70, 90, 110, 130, 150]); h = random.randint(90, 250)
    b.append(f'<rect x="{x}" y="{300-h}" width="{w}" height="{h}" fill="#0b0d11"/>')
    for wy in range(300-h+18, 290, 26):
        for wx in range(x+12, x+w-14, 22):
            b.append(f'<rect x="{wx}" y="{wy}" width="9" height="12" fill="#151922"/>')
    x += w + random.choice([0, 4, 8])
sky = "".join(b)
html = f'''<!doctype html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Inter+Tight:wght@600;700;800&family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
<style>
*{{margin:0;box-sizing:border-box}}
html,body{{width:1600px;height:900px;overflow:hidden}}
body{{position:relative;background:radial-gradient(900px 620px at 1170px 470px,#3a2a16 0%,#1a1712 38%,#0f1115 70%);font-family:Inter,sans-serif;color:#f4f1ea}}
.city{{position:absolute;left:0;bottom:0;width:1600px;height:300px;opacity:.95}}
.top{{position:absolute;left:96px;top:70px;display:flex;align-items:center;gap:14px}}
.top svg{{width:44px;height:44px}} .top b{{font:700 30px/1 "Inter Tight",sans-serif;letter-spacing:-.03em}}
.copy{{position:absolute;left:96px;top:166px;width:760px}}
.alert{{display:flex;align-items:center;gap:12px;font:600 19px/1.35 Inter;color:#ff8a7f;letter-spacing:.06em;text-transform:uppercase}}
.alert i{{width:10px;height:10px;border-radius:50%;background:#ff4b3e;box-shadow:0 0 0 6px rgba(255,75,62,.18)}}
h1{{margin-top:30px;font:800 76px/1.03 "Inter Tight",sans-serif;letter-spacing:-.028em}}
h1 span{{color:#ffcf8a}}
p{{margin-top:30px;width:640px;font-size:25px;line-height:1.45;color:#c9c4b9}}
.src{{position:absolute;left:96px;bottom:54px;font:500 16px/1.4 Inter;color:#8a8579}}
.url{{position:absolute;right:96px;bottom:50px;font:700 34px/1 Inter;letter-spacing:-.01em;color:#fff}}
.url i{{font-style:normal;color:#ff5a4d}}
/* laptop */
.glow{{position:absolute;left:880px;top:200px;width:640px;height:520px;background:radial-gradient(closest-side,rgba(255,196,120,.32),rgba(255,196,120,0));filter:blur(10px)}}
.lap{{position:absolute;left:900px;top:236px;width:600px}}
.scr{{height:372px;background:#fbfaf7;border:14px solid #1c1d21;border-bottom-width:18px;border-radius:14px 14px 0 0;overflow:hidden;color:#17171a;box-shadow:0 0 90px rgba(255,200,130,.35)}}
.base{{height:20px;margin:0 -44px;background:linear-gradient(#3a3b40,#1e1f23);border-radius:0 0 16px 16px}}
.nav{{display:flex;align-items:center;gap:8px;padding:12px 18px;border-bottom:1px solid #e4e1da;font:600 13px Inter}}
.nav svg{{width:20px;height:20px}} .nav .off{{margin-left:auto;font:600 11px Inter;color:#5c5b60;border:1px solid #d6d2c9;padding:4px 8px;border-radius:3px}}
.in{{padding:16px 20px}}
.in h3{{font:700 22px/1.15 "Inter Tight",sans-serif;letter-spacing:-.01em;margin-bottom:12px}}
.em{{border-left:4px solid #d52b1e;background:#fdf0ee;padding:10px 12px;font:600 14px Inter;color:#b3170c;margin-bottom:10px}}
.row{{display:flex;justify-content:space-between;padding:9px 2px;border-bottom:1px solid #ece9e2;font:600 14px Inter}}
.row span{{font-weight:400;color:#6b6a70}}
</style></head><body>
<svg class="city" viewBox="0 0 1600 300" preserveAspectRatio="none">{sky}</svg>
<div class="top"><svg viewBox="0 0 40 40">{mark}</svg><b>Lodge Kit</b></div>
<div class="copy"><div class="alert"><i></i>Canada&rsquo;s Cyber Centre: prepare for digital disruptions</div>
<h1>The internet goes down.<br><span>Your family still<br>needs answers.</span></h1>
<p>Maps of Canada, your outage plan, first aid and a private AI, ready on your laptop with the Wi-Fi off. Free.</p></div>
<div class="glow"></div>
<div class="lap"><div class="scr">
  <div class="nav"><svg viewBox="0 0 40 40">{mark}</svg>Lodge<span class="off">Wi-Fi off &middot; working</span></div>
  <div class="in">
    <h3>Everything here works with Wi-Fi off.</h3>
    <div class="em">Power out or roads closed? &rarr; What to do now</div>
    <div class="row">Map of Canada <span>street by street</span></div>
    <div class="row">Outage plan <span>numbers &amp; meeting place</span></div>
    <div class="row">First aid &amp; water <span>WikiMed, guides</span></div>
    <div class="row">Wikipedia <span>encyclopedia, offline</span></div>
    <div class="row">Ask Lodge <span>private AI, offline</span></div>
  </div>
</div><div class="base"></div></div>
<div class="src">Source: Canadian Centre for Cyber Security, Digital disruption checklist, Dec 15, 2026</div>
<div class="url">lodgekit<i>.ca</i></div>
</body></html>'''
open(out, "w").write(html); print("ok")
