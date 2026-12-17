import re, sys
site = open(sys.argv[1]).read()
out = sys.argv[2]

def grab(start, end="</svg>"):
    i = site.index(start); j = site.index(end, i) + len(end)
    return site[i:j]

scene = grab('<svg class="scene"')
scene = scene.replace('<rect width="1440" height="240" fill="url(#sky)"/>', '')
# mascot ends at the badge group's closing svg; find the mascot svg by balanced search
i = site.index('<svg class="mascot"')
depth, k = 0, i
for m in re.finditer(r'<svg\b|</svg>', site[i:]):
    depth += 1 if m.group() != '</svg>' else -1
    if depth == 0:
        k = i + m.end(); break
mascot = site[i:k]
mark = re.search(r'<symbol id="mark" viewBox="0 0 40 40">(.*?)</symbol>', site, re.S).group(1)

html = f'''<!doctype html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Inter+Tight:wght@600;700&family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
<style>
*{{margin:0;box-sizing:border-box}}
html,body{{width:1600px;height:900px;overflow:hidden}}
body{{position:relative;background:linear-gradient(#e4ecf2,#f7f9fb 62%);font-family:Inter,sans-serif;color:#17171a}}
.scene{{position:absolute;left:0;bottom:0;width:1600px;height:300px}}
.mascot{{position:absolute;width:400px;right:150px;bottom:-8px}}
.top{{position:absolute;left:104px;top:84px;display:flex;align-items:center;gap:14px}}
.top svg{{width:52px;height:52px}}
.top b{{font:700 38px/1 "Inter Tight",sans-serif;letter-spacing:-.03em}}
.copy{{position:absolute;left:104px;top:196px;width:960px}}
.kick{{font:600 24px/1.3 Inter,sans-serif;color:#b3170c;margin-bottom:22px}}
h1{{font:700 86px/1.02 "Inter Tight",sans-serif;letter-spacing:-.04em}}
h1 span{{color:#d52b1e}}
p{{margin-top:28px;font-size:29px;line-height:1.4;color:#3d3d44;max-width:860px}}
.url{{position:absolute;right:104px;top:92px;font:600 30px/1 Inter,sans-serif;color:#17171a;letter-spacing:-.01em}}
.url i{{font-style:normal;color:#d52b1e}}
</style></head><body>
{scene}
{mascot}
<div class="top"><svg viewBox="0 0 40 40">{mark}</svg><b>Lodge Kit</b></div>
<div class="url">lodgekit<i>.ca</i></div>
<div class="copy">
  <div class="kick">Free outage kit for Canadians</div>
  <h1>Download it tonight.<br><span>When the power goes out,<br>it&rsquo;s all you need.</span></h1>
  <p>Wikipedia, first-aid guides, maps of Canada and a private AI, all on your own computer. No internet needed.</p>
</div>
</body></html>'''
open(out, "w").write(html)
print("ok", len(scene), len(mascot))
