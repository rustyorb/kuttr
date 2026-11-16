"""Exercise the standalone package, with no Python or source files inside it."""
from pathlib import Path
import base64
import io
import json
import subprocess
import time
import urllib.request
from PIL import Image, ImageDraw

exe=Path('dist/kuttr/kuttr.exe').resolve()
process=subprocess.Popen([str(exe),'--serve','--port','8767'],cwd=str(exe.parent),creationflags=0x08000000)
token=''
def api(path,data=None):
    req=urllib.request.Request('http://127.0.0.1:8767/api/'+path,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json','X-Kuttr-Token':token})
    with urllib.request.urlopen(req,timeout=30) as r:return json.load(r)
try:
    for _ in range(60):
        try:token=api('bootstrap')['token'];break
        except OSError:time.sleep(.25)
    assert token, 'Packaged service failed to start'
    assert api('bootstrap')['name']=='kuttr'
    fonts=api('fonts');assert fonts
    font=next(f for f in fonts if f['name']=='Arial Bold')
    text=api('text',{'text':'kuttr','font':font['id'],'height':30})
    assert text['paths'] and abs(text['height']-30)<.01
    art=api('import/svg',{'svg':'<svg xmlns="http://www.w3.org/2000/svg"><rect x="0" y="0" width="40mm" height="20mm"/></svg>'})
    assert abs(art['width']-40)<.01
    welded=api('weld',{'groups':[art['paths']]});assert welded['paths']
    im=Image.new('RGB',(100,100),'white');ImageDraw.Draw(im).ellipse((10,10,90,90),fill='black')
    stream=io.BytesIO();im.save(stream,format='PNG')
    traced=api('trace',{'image':base64.b64encode(stream.getvalue()).decode(),'width':100})
    assert traced['paths']
    layered=api('trace',{'image':base64.b64encode(stream.getvalue()).decode(),'width':100,'colors':2})
    assert len(layered['layers'])==1 and layered['layers'][0]['color'].startswith('#')
    plt=api('import/vector',{'name':'square.plt','data':base64.b64encode(b'IN;PA;PU0,0;PD400,0,400,400,0,400,0,0;PU;').decode()})
    assert (plt['width'],plt['height'])==(10,10)
    import pymupdf
    doc=pymupdf.open();page=doc.new_page(width=200,height=100);shape=page.new_shape();shape.draw_rect(pymupdf.Rect(72,36,144,72));shape.finish(color=(0,0,0));shape.commit()
    pdf=api('import/vector',{'name':'box.pdf','data':base64.b64encode(doc.tobytes()).decode()})
    assert abs(pdf['width']-25.4)<.05, pdf['width']
    page.insert_text((20,90),'SALE',fontsize=20,fontname='helv')
    lettered=api('import/vector',{'name':'sale.pdf','data':base64.b64encode(doc.tobytes()).decode()})
    assert len(lettered['paths'])>=5 and any('outlined' in w for w in lettered['warnings'])
    svgtext=api('import/svg',{'svg':'<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="50mm" viewBox="0 0 100 50"><text x="5" y="30" font-family="Arial" font-size="20">H</text></svg>'})
    assert abs(svgtext['height']-14.3)<.5, svgtext['height']
    import ezdxf
    from ezdxf import units
    drawing=ezdxf.new('R2010');drawing.units=units.IN;drawing.modelspace().add_lwpolyline([(0,0),(2,0),(2,1),(0,1)],close=True);drawing.modelspace().add_text('A',dxfattribs={'insert':(0,2),'height':0.5})
    text_stream=io.StringIO();drawing.write(text_stream)
    dxf=api('import/vector',{'name':'box.dxf','data':base64.b64encode(text_stream.getvalue().encode()).decode()})
    assert abs(dxf['width']-50.8)<.05 and len(dxf['paths'])>=3, (dxf['width'],len(dxf['paths']))
    paths=[{**p,'points':[[x+10,y+10] for x,y in p['points']]} for p in art['paths']]
    job=api('prepare',{'paths':paths,'width':100,'height':100})
    assert 'PD' in job['hpgl']
    assert abs(api('offset',{'groups':[paths],'distance':2,'join':'mitre'})['width']-44)<.01
    assert api('hatch',{'groups':[paths],'spacing':2,'angle':30})['paths'] and len(api('split',{'paths':paths+[{'points':[[70,70],[80,70],[80,80]],'closed':True}]})['objects'])==2
    assert api('text',{'text':'kuttr','font':font['id'],'height':30,'bend':120})['height']>31
    # Single-line pen fonts are data files beside the package: the frozen app must find them.
    assert sum(1 for f in fonts if f.get('line'))==11
    line=api('text',{'text':'kuttr','font':'line:futural','height':30});assert abs(line['height']-30)<.01 and not any(p['closed'] for p in line['paths'])
    inked=api('prepare',{'paths':[{**p,'piece':0} for p in paths],'width':100,'height':100,'pen':{'tip':1,'fill':'fill'}});assert inked['pen']['fill']=='fill' and any(p.get('ink') for p in inked['paths'])
    assert api('prepare',{'paths':paths+[{**p,'points':[[x,y+40] for x,y in p['points']]} for p in paths],'width':100,'height':100,'weedBox':True,'weedLines':'h'})['weedLines']==1
    assert api('settings')=={'presets':{}} or 'presets' in api('settings')
    assert isinstance(api('history'),list)
    library=api('library');assert len(library['packs'])>=5 and sum(len(v) for v in library['items'].values())>10000
    with urllib.request.urlopen('http://127.0.0.1:8767/library/font-awesome/dragon.svg') as r:assert b'<svg' in r.read()
    assert api('qr',{'text':'kuttr','size':30})['width']==30
    assert api('nest',{'parts':[[paths]],'width':100,'height':100})['used']<=30
    assert api('prepare',{'paths':paths,'width':100,'height':100,'order':'travel','passes':2,'overcut':1,'dedupe':True,'preflight':True})['passes']==2
    assert isinstance(api('devices')['printers'],list)
    with urllib.request.urlopen('http://127.0.0.1:8767/') as r:assert b'<title>kuttr</title>' in r.read()
    print('PASS: standalone package serves dark UI, lists fonts/devices, outlines text, imports SVG, PDF, DXF and HP-GL at physical scale, outlines text in SVG, PDF and DXF, welds, traces raster images in one and two colors, and generates HP-GL. No hardware job submitted.')
finally:
    process.terminate()
    process.wait(timeout=15)
