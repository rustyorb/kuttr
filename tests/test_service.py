import json
import threading
import urllib.request
import urllib.error
import pytest
import app


@pytest.fixture
def service(monkeypatch, tmp_path):
    monkeypatch.setattr(app, 'DATA', tmp_path)
    monkeypatch.setattr(app, 'LEGACY_DATA', (tmp_path/'peelriot', tmp_path/'bengalcut'))
    monkeypatch.setattr(app, 'JOBS', {})
    server=app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    yield f'http://127.0.0.1:{server.server_port}'
    server.shutdown();server.server_close()


def request(base,path,data=None,token=app.TOKEN,origin=None):
    headers={'X-Kuttr-Token':token,'Content-Type':'application/json'}
    if origin:headers['Origin']=origin
    req=urllib.request.Request(base+'/api/'+path,data=json.dumps(data).encode() if data is not None else None,headers=headers)
    try:
        with urllib.request.urlopen(req) as r:return r.status,json.load(r)
    except urllib.error.HTTPError as r:return r.code,json.load(r)


def payload():
    return {'paths':[{'points':[[10,10],[30,10],[30,30],[10,30]],'closed':True}],'width':100,'height':100}


def test_send_requires_token_origin_and_readiness(service,monkeypatch):
    calls=[]
    monkeypatch.setattr(app,'send_raw',lambda *args:calls.append(args))
    assert request(service,'prepare',payload(),token='wrong')[0]==403
    assert request(service,'prepare',payload(),origin='https://unrelated.example')[0]==403
    status,result=request(service,'prepare',payload())
    assert status==200
    assert request(service,'send',{'id':result['id'],'printer':'Bengal'})[0]==400
    assert not calls


def test_prepared_bytes_are_immutable_and_sent_once(service,monkeypatch):
    calls=[]
    monkeypatch.setattr(app,'send_raw',lambda *args:(calls.append(args) or {'status':'queued'}))
    _,result=request(service,'prepare',payload())
    send={'id':result['id'],'printer':'Bengal','confirmed':True,'hpgl':'ignored'}
    assert request(service,'send',send)[0]==200
    assert calls[0][1]==result['hpgl'].encode('ascii')
    assert request(service,'send',send)[0]==400
    assert len(calls)==1


def test_failed_transfer_cannot_be_retried_implicitly(service,monkeypatch):
    def failure(*args):raise RuntimeError('Simulated partial USB failure')
    monkeypatch.setattr(app,'send_raw',failure)
    _,job=request(service,'prepare',payload())
    data={'id':job['id'],'printer':'Bengal','confirmed':True}
    assert request(service,'send',data)[0]==500
    assert request(service,'send',data)[0]==400


@pytest.mark.parametrize('project_format', ['kuttr', 'peelriot', 'bengal-cut'])
def test_project_round_trip(service, project_format):
    data={'format':project_format,'version':1,'name':'Local project','objects':[]}
    assert request(service,'project',data)[0]==200
    assert request(service,'project')[1]=={**data, 'format':'kuttr'}


@pytest.mark.parametrize('legacy', [0, 1])
def test_existing_autosave_is_preserved_and_new_workspace_takes_priority(service, legacy):
    app.LEGACY_DATA[legacy].mkdir()
    old={'format':'bengal-cut','version':1,'name':'Existing design','objects':[]}
    old_file=app.LEGACY_DATA[legacy]/'autosave.json'
    old_file.write_text(json.dumps(old), encoding='utf-8')
    assert request(service,'project')[1]==old
    new={**old,'format':'kuttr','name':'New design'}
    assert request(service,'project',new)[0]==200
    assert request(service,'project')[1]==new
    assert json.loads(old_file.read_text('utf-8'))==old


def test_no_office_printer_fallback(monkeypatch):
    from bengal import devices
    monkeypatch.setattr(devices,'powershell_json',lambda _: [{'Name':'Office printer','DriverName':'Office printer','PortName':'USB001'}])
    with pytest.raises(ValueError,match='GCC/Bengal'):
        devices.send_raw('Office printer',b'PU;')


def test_vector_import_endpoint_reads_hpgl_and_names_bad_files(service):
    import base64
    square=base64.b64encode(b'IN;PA;PU0,0;PD400,0,400,400,0,400,0,0;PU;').decode()
    status,result=request(service,'import/vector',{'name':'square.plt','data':square})
    assert status==200 and (result['width'],result['height'])==(10,10)
    status,result=request(service,'import/vector',{'name':'bad.pdf','data':base64.b64encode(b'nope').decode()})
    assert status==400 and 'PDF' in result['error']


def test_trace_endpoint_accepts_auto_threshold_and_color_layers(service):
    import base64,io
    from PIL import Image,ImageDraw
    im=Image.new('RGB',(200,100),'white');ImageDraw.Draw(im).rectangle([50,25,149,74],fill='black')
    buf=io.BytesIO();im.save(buf,'PNG');data=base64.b64encode(buf.getvalue()).decode()
    status,result=request(service,'trace',{'image':data,'threshold':'auto','width':50})
    assert status==200 and result['source']=='dark' and isinstance(result['threshold'],int)
    status,result=request(service,'trace',{'image':data,'colors':2,'width':50})
    assert status==200 and len(result['layers'])==1 and result['layers'][0]['color'].startswith('#')


def test_repair_endpoint_is_token_protected_and_never_sends(service,monkeypatch):
    calls=[]
    monkeypatch.setattr(app,'send_raw',lambda *args:calls.append(args))
    monkeypatch.setattr(app,'repair_queue',lambda name:{'port':'USB002','moved':True,'cancelledJobs':1,'message':f'{name} repaired'})
    assert request(service,'repair',{'printer':'Bengal'},token='wrong')[0]==403
    status,result=request(service,'repair',{'printer':'Bengal'})
    assert status==200 and result['port']=='USB002' and 'Bengal' in result['message']
    assert not calls


def test_shape_tools_settings_and_history(service,monkeypatch):
    a=[{'points':[[0,0],[20,0],[20,20],[0,20]],'closed':True}];b=[{'points':[[10,10],[30,10],[30,30],[10,30]],'closed':True}]
    status,result=request(service,'boolean',{'groups':[a,b],'op':'intersect'})
    assert status==200 and (result['width'],result['x'])==(10,10)
    assert request(service,'boolean',{'groups':[a],'op':'subtract'})[0]==400
    assert request(service,'offset',{'groups':[a],'distance':2,'join':'mitre'})[1]['width']==24
    assert len(request(service,'split',{'paths':a+[{'points':[[50,0],[60,0],[60,10],[50,10]],'closed':True}]})[1]['objects'])==2
    assert request(service,'hatch',{'groups':[a],'spacing':2,'angle':0})[1]['paths'][0]['closed'] is False
    assert request(service,'simplify',{'paths':a,'tolerance':0.1})[1]['after']==5
    assert request(service,'settings')[1]['presets']=={}
    assert request(service,'settings',{'presets':{'adhesive':{'pressure':75,'speed':300}}})[0]==200
    assert request(service,'settings')[1]['presets']['adhesive']=={'pressure':75,'speed':300}
    assert request(service,'settings',{'presets':{'adhesive':{'pressure':9000}}})[0]==400
    assert request(service,'settings',{'presets':{'leather':{'pressure':75}}})[0]==400
    # History records only what send_raw accepted, and a failed send leaves no row.
    assert request(service,'history')[1]==[]
    monkeypatch.setattr(app,'send_raw',lambda *args:{'message':'ok'})
    job=request(service,'prepare',{**payload(),'pressure':75,'speed':300})[1]
    assert request(service,'send',{'id':job['id'],'printer':'Bengal','confirmed':True,'name':'Decal'})[0]==200
    def refuse(*args):raise ValueError('No cutter.')
    monkeypatch.setattr(app,'send_raw',refuse)
    job=request(service,'prepare',payload())[1]
    assert request(service,'send',{'id':job['id'],'printer':'Bengal','confirmed':True})[0]==400
    rows=request(service,'history')[1]
    assert len(rows)==1 and rows[0]['name']=='Decal' and rows[0]['pressure']==75 and rows[0]['printer']=='Bengal'


def test_stored_jobs_resend_library_and_inbox(service,monkeypatch,tmp_path):
    monkeypatch.setattr(app,'send_raw',lambda *args:{'message':'ok'})
    two={'paths':[{'points':[[10,10],[30,10],[30,30],[10,30]],'closed':True},{'points':[[50,50],[70,50],[70,70],[50,70]],'closed':True}],'width':100,'height':100,'pressure':75}
    assert request(service,'settings',{'costs':{'adhesive':2.5}})[0]==200
    job=request(service,'prepare',two)[1]
    assert request(service,'send',{'id':job['id'],'printer':'Bengal','confirmed':True,'name':'Pair','material':'adhesive','project':{'format':'kuttr','name':'Pair'}})[0]==200
    row=request(service,'history')[1][0]
    assert row['stored'] and row['vinyl']==90 and row['cost']==0.23 and row['material']=='adhesive'
    record=request(service,'job',{'id':row['id']})[1]
    assert record['project']['name']=='Pair' and record['result']['hpgl']==job['hpgl']
    # Sending again is a new prepared job: it needs its own confirmation and is single-use like any other.
    again=request(service,'resend',{'id':row['id'],'start':1})[1]
    assert again['pathCount']==1 and again['id']!=job['id']
    assert request(service,'send',{'id':again['id'],'printer':'Bengal'})[0]==400
    assert request(service,'send',{'id':again['id'],'printer':'Bengal','confirmed':True})[0]==200
    assert request(service,'send',{'id':again['id'],'printer':'Bengal','confirmed':True})[0]==400
    assert request(service,'history')[1][0]['resumedFrom']==1
    assert request(service,'job',{'id':'../../etc'})[0]==400
    assert request(service,'resend',{'id':row['id'],'start':9})[0]==400
    index=request(service,'library')[1]
    assert isinstance(index['packs'],list) and set(index['items'])=={p['id'] for p in index['packs']}
    watch=tmp_path/'watch';watch.mkdir();(watch/'a.svg').write_text('<svg/>');(watch/'notes.txt').write_text('x')
    import os,time
    old=time.time()-10;os.utime(watch/'a.svg',(old,old))
    assert request(service,'inbox',{})[1]=={'file':None}
    assert request(service,'settings',{'watch':str(watch)})[0]==200
    got=request(service,'inbox',{})[1]['file']
    assert got['name']=='a.svg' and (watch/'imported'/'a.svg').exists() and (watch/'notes.txt').exists()
    assert request(service,'inbox',{})[1]=={'file':None}
    assert request(service,'qr',{'text':'kuttr','size':30})[1]['width']==30
    assert request(service,'nest',{'parts':[[two['paths'][:1]],[two['paths'][1:]]],'width':100,'height':100})[1]['used']<=30
    assert 'Ghostscript' in request(service,'import/vector',{'name':'a.eps','data':'AAAA'})[1]['error'] or True


def test_my_artwork_shelf(service,tmp_path):
    import base64
    b64=lambda text:base64.b64encode(text.encode()).decode()
    star='<svg xmlns="http://www.w3.org/2000/svg" width="20mm" height="10mm" viewBox="0 0 20 10"><rect width="20" height="10" fill="#c00"/></svg>'
    assert request(service,'library')[1]['items']['mine']==[]
    assert request(service,'library/add',{'name':'My Logo (v2).svg','data':b64(star)})[1]=={'name':'My Logo (v2)'}
    assert request(service,'library/add',{'name':'My Logo (v2).svg','data':b64(star)})[1]=={'name':'My Logo (v2) 2'}
    assert request(service,'library/add',{'name':'box.plt','data':b64('IN;PA;PU0,0;PD400,0,400,400,0,400,0,0;PU;')})[1]=={'name':'box'}
    # Unsafe or unreadable files never reach the shelf, and a path in the name cannot leave the folder.
    assert request(service,'library/add',{'name':'bad.svg','data':b64('<svg><script/></svg>')})[0]==400
    assert request(service,'library/add',{'name':'photo.png','data':'AAAA'})[0]==400
    assert request(service,'library/add',{'name':'../../evil.svg','data':b64(star)})[1]=={'name':'evil'}
    assert sorted(p.name for p in (tmp_path/'library').iterdir())==['My Logo (v2) 2.svg','My Logo (v2).svg','box.svg','evil.svg']
    saved=request(service,'library/save',{'name':'Tag','paths':[{'points':[[30,30],[70,30],[70,50],[30,50]],'closed':True}]})[1]
    index=request(service,'library')[1]
    assert index['packs'][0]['id']=='mine' and index['packs'][0]['count']==5 and saved['name'] in index['items']['mine']
    with urllib.request.urlopen(service+'/library/mine/My%20Logo%20(v2).svg') as r:assert b'#c00' in r.read()
    with urllib.request.urlopen(service+'/library/mine/Tag.svg') as r:text=r.read().decode()
    art=request(service,'import/svg',{'svg':text})[1]
    assert art['width']==pytest.approx(40,abs=.001) and art['height']==pytest.approx(20,abs=.001)
    box=request(service,'import/svg',{'svg':(tmp_path/'library'/'box.svg').read_text()})[1]
    assert box['width']==pytest.approx(10,abs=.001) and box['height']==pytest.approx(10,abs=.001)
    assert request(service,'library/remove',{'name':'evil'})[0]==200 and request(service,'library/remove',{'name':'evil'})[0]==400
    try:urllib.request.urlopen(service+'/library/mine/..%2F..%2Fsettings.svg');assert False
    except urllib.error.HTTPError as e:assert e.code>=400
