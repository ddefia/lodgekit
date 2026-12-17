import re, sys
site = open(sys.argv[1]).read(); out = sys.argv[2]
i = site.index('<svg class="mascot"'); depth = 0
for m in re.finditer(r'<svg\b|</svg>', site[i:]):
    depth += 1 if m.group() != '</svg>' else -1
    if depth == 0: k = i + m.end(); break
mascot = site[i:k]
mark = re.search(r'<symbol id="mark" viewBox="0 0 40 40">(.*?)</symbol>', site, re.S).group(1)
html = f'''<!doctype html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Inter+Tight:wght@600;700&family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;600&display=swap" rel="stylesheet">
<style>
*{{margin:0;box-sizing:border-box}}
html,body{{width:1600px;height:900px;overflow:hidden}}
body{{position:relative;background:#f6f4f0;font-family:Inter,sans-serif;color:#17171a}}
.band{{position:absolute;left:0;top:0;bottom:0;width:14px;background:#d52b1e}}
.top{{position:absolute;left:96px;top:72px;display:flex;align-items:center;gap:14px}}
.top svg{{width:48px;height:48px}} .top b{{font:700 34px/1 "Inter Tight",sans-serif;letter-spacing:-.03em}}
.copy{{position:absolute;left:96px;top:190px;width:640px}}
.kick{{font:600 22px/1.3 Inter;color:#b3170c;margin-bottom:20px;letter-spacing:.01em}}
h1{{font:700 86px/1 "Inter Tight",sans-serif;letter-spacing:-.032em}}
h1 span{{color:#d52b1e}}
p{{margin-top:30px;font-size:26px;line-height:1.42;color:#3d3d44}}
.list{{margin-top:34px;display:grid;grid-template-columns:1fr 1fr;gap:10px 28px;font:500 21px/1.3 Inter;color:#17171a}}
.list div{{padding-left:22px;position:relative}}
.list div:before{{content:"";position:absolute;left:0;top:9px;width:10px;height:10px;background:#d52b1e}}
.term{{position:absolute;right:88px;top:196px;width:760px;background:#141416;border-radius:6px;color:#e8e6e1;
  font:400 19px/1.62 "JetBrains Mono",monospace;overflow:hidden;box-shadow:0 30px 70px rgba(20,20,22,.22)}}
.bar{{height:40px;background:#232326;display:flex;align-items:center;gap:8px;padding:0 16px}}
.bar i{{width:12px;height:12px;border-radius:50%;background:#4a4a50}}
.bar em{{margin-left:12px;font:500 15px Inter;color:#8d8b86;font-style:normal}}
.body{{padding:22px 26px 26px}}
.p{{color:#8d8b86}} .c{{color:#fff}} .g{{color:#7fd08a}} .y{{color:#f0c674}} .r{{color:#ff7a6e}} .d{{color:#8d8b86}}
.cur{{display:inline-block;width:11px;height:21px;background:#e8e6e1;vertical-align:-4px}}
.mascot{{position:absolute;width:250px;right:46px;bottom:-14px}}
.url{{position:absolute;left:96px;bottom:64px;font:600 30px/1 Inter;letter-spacing:-.01em}}
.url i{{font-style:normal;color:#d52b1e}}
.free{{position:absolute;left:330px;bottom:66px;font:500 21px/1 Inter;color:#5c5b60}}
</style></head><body>
<div class="band"></div>
<div class="top"><svg viewBox="0 0 40 40">{mark}</svg><b>Lodge Kit</b></div>
<div class="copy">
  <div class="kick">CANADA&rsquo;S OFFLINE OUTAGE KIT</div>
  <h1>One paste.<br><span>Ready for the<br>next outage.</span></h1>
  <p>Copy one line from lodgekit.ca into Terminal. It checks the files, downloads everything, and works with Wi-Fi off.</p>
  <div class="list"><div>Wikipedia &amp; WikiMed</div><div>Maps of Canada</div><div>33 books</div><div>Outage &amp; first-aid steps</div><div>Private AI</div><div>Sudoku &amp; solitaire</div></div>
</div>
<div class="term"><div class="bar"><i></i><i></i><i></i><em>Terminal</em></div><div class="body">
<div><span class="p">~ %</span> <span class="c">bash &lt;(curl -fsSL https://lodgekit.ca/install.sh) \\</span></div>
<div class="c">&nbsp;&nbsp;--tier shelf --region canada,ottawa</div>
<div>&nbsp;</div>
<div><span class="g">&#10003;</span> Fingerprint matches lodgekit.ca and GitHub</div>
<div><span class="d">&middot;</span> Wikipedia, WikiMed, iFixit</div>
<div><span class="d">&middot;</span> Map of Canada + Ottawa</div>
<div><span class="d">&middot;</span> 33 books, outage guides</div>
<div><span class="d">&middot;</span> Llama 3.2 3B, runs offline</div>
<div>&nbsp;</div>
<div>Total download: <span class="y">21.1 GB</span></div>
<div>Go ahead? [Y/n] <span class="c">y</span></div>
<div><span class="g">&#10003; Done.</span> Turn Wi-Fi off. Lodge still works.</div>
<div><span class="p">~ %</span> <span class="cur"></span></div>
</div></div>
{mascot}
<div class="url">lodgekit<i>.ca</i></div>
<div class="free">Free &middot; English &amp; fran&ccedil;ais &middot; Mac &amp; Windows</div>
</body></html>'''
open(out, "w").write(html); print("ok")
