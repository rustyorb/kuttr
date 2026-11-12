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
