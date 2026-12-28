"""Isolated loopback fixture. Simulates all cloud responses without billing."""
import os,sys,uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ['LAMP_DATA']='.test-suite/'+uuid.uuid4().hex
os.environ['DASHSCOPE_API_KEY']='test-only'
os.environ['IMAGE_MODEL']='qwen-image-3.0'
os.environ['IMAGE_PRICE']='0.18'
os.environ['IMAGE_INPUT_PRICE']='0.02'
import server,cloud,threading,io,json
from PIL import Image
calls=[]
def offline(url,body=None,async_mode=False):
    if url=='/compatible-mode/v1/models':return {'data':[{'id':'qwen-image-3.0'}]}
    if url.startswith('/api/v1/tasks/'):
        return {'output':{'task_status':'SUCCEEDED','choices':[{'message':{'content':[{'image':'offline:'+url.split('/')[-1]}]}}]}}
    assert url=='/api/v1/services/aigc/image-generation/generation' and async_mode
    assert body['model']=='qwen-image-3.0'
    content=body['input']['messages'][0]['content']
    assert 'text' in content[-1] and all(c['image'].startswith('data:image/jpeg;base64,') for c in content[:-1])
    assert body['parameters']['n']==1 and not body['parameters']['watermark']
    calls.append(body)
    return {'output':{'task_id':str(len(calls))}}
def download(url):
    body=calls[int(url.split(':')[1])-1]
    size=tuple(map(int,body['parameters']['size'].split('*')))
    if '黑白蒙版' in body['input']['messages'][0]['content'][-1]['text']:
        im=Image.open(server.WEB/'lamp.png').getchannel('A').resize(size)
    else:im=Image.open(server.ROOT/'tests/space.png').resize(size)
    b=io.BytesIO()
    im.save(b,'PNG')
    return b.getvalue()
cloud.api=offline
cloud.download=download
class Fixture(server.Handler):
    def do_GET(self):
        if self.path=='/fixture-only':
            self.send_response(204);self.end_headers()
        else:super().do_GET()

if __name__=='__main__':
    assert 'test-only' not in json.dumps(cloud.config())
    for kind,rate in [('空景',.18),('商品场景',.20),('抠图',.20),('修补',.20)]:
        assert cloud.quote(dict(cloud=kind,consent=True,cap=rate))==rate
    for d in [dict(consent=False,cap=1),dict(consent=True,cap=.19),dict(consent=True,cap=.20,room='ref')]:
        try:cloud.quote(dict(cloud='商品场景',**d))
        except ValueError:pass
        else:raise AssertionError()
    assert cloud.quote(dict(cloud='商品场景',consent=True,cap=.22,room='ref'))==.22
    assert not calls
    print('PASS config, caps, consent, 0/1/2 references. Offline server on 8782',flush=True)
    threading.Thread(target=server.worker,daemon=True).start()
    server.ThreadingHTTPServer(('127.0.0.1',8782),Fixture).serve_forever()
