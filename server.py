from jobs import *
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import mimetypes, webbrowser, argparse
from urllib.parse import urlparse,unquote
WEB=ROOT/'web'
def bulk(ids):
    result=uid()+'.zip'; errors=[]
    with zipfile.ZipFile(path(result),'w',zipfile.ZIP_DEFLATED) as z:
        for pid in dict.fromkeys(ids):
            p=get(pid)
            try:
                pack=package(p,False)
                with zipfile.ZipFile(path(pack['file'])) as src:
                    for name in src.namelist():
                        kind=next((a['kind'] for a in p['assets'] if a['selected'] and '_'+safe(a['title'])+'_' in name),'清单')
                        z.writestr(safe(p['card']['sku'])+'/'+safe(p['card'].get('variant','单规格'))+'_'+pid[:6]+'/'+kind+'/'+name,src.read(name))
                for a in p['assets']:
                    if a['state'] not in ['通过','旧版']:errors.append([label(p),a['title'],a['state']])
            except ValueError as e:errors.append([label(p),'整款',str(e)])
        z.writestr('缺失清单.csv',csvdata([['款式','项目','问题']]+errors))
    return dict(file=result,name='分批导出.zip')
def listjobs():
    with lock:
        hidden={r[0] for r in db.execute("SELECT id FROM records WHERE kind='trash'")}
        return [{k:v for k,v in j.items() if k not in ['opt','meta','token']} for j in records('job') if j.get('pid') not in hidden]

def api_action(action,d):
    if action=='init':
        return dict(projects=[summary(p) for p in records('project')],presets=PRESETS,fields=FIELDS,cloud=config(),jobs=listjobs(),recipes=records('recipe'),types=TYPES)
    if action=='jobs': return listjobs()
    if action=='bin':return recycle_list()
    if action in ('remove','recover'):return recycle(d,restore=action=='recover')
    if action=='diagnose':return diagnose()
    if action=='sample':return create(ingest((WEB/'lamp.png').read_bytes())|dict(view='正面',name='示例灯.png'),dict(sku='DEMO-'+uid()[:5],name='示例 · 星轨吊灯',category='吊灯',anchor='顶装'))
    if action=='new':
        src=get(d['upload'],'upload')
        src.update(view=d.get('view','正面'))
        p=create(src,d.get('card'))
        if d.get('batch'):
            p['batch']=d['batch'];log(p,'批次导入')
        return p
    if action=='recipe':return put('recipe',dict(id=uid(),title=d['title'],opt=d['opt']))
    if action=='bulk':return bulk(d['ids'])
    if action=='control':return control(d['jid'],d['cmd'])
    p=get(d['id'])
    if action=='get':return p
    if action=='queue':return enqueue(p['id'],d['mode'],d['opt'],d.get('token'))
    if action=='board':return shots(p,int(d['seconds']),d.get('scene'))
    if action=='filmstrip':
        if not p['confirmed']:raise ValueError('请先确认母版')
        return movie(p,d['opt'],lambda _:None,True)
    if action=='pagesPreview':
        if not p['confirmed']:raise ValueError('请先确认母版')
        pages,missing=cards(p,d['opt'])
        return dict(pages=pages,missing=missing)
    if action=='backup':return backup(p)
    if action=='oldLamp':
        return dict(file=select_old(read(d['room']),d['room'],d['box'],d.get('pad',6)))
    if action=='analyze':return analyze_space(read(d['room']),d['anchor'])
    if action=='localProof':
        opt=d['opt']
        m=current(p)
        if not p['confirmed']:raise ValueError('请先确认母版')
        return scene(m,opt,d.get('swap',False))
    if action=='attachRoom':
        with lock:
            q=get(d['id'])
            if q['rev']!=d['rev']:raise ValueError('产品已更新，请刷新')
            return attach_room(q,get(d['upload'],'upload'))
    if action=='preview':
        opt=d['opt']
        if opt.get('room'):im=read(opt['room'],'RGB')
        else: im=room(opt['preset'])
        return dict(file=save(ImageOps.fit(im,dimensions(opt['ratio'],1080),R,centering=(.5,0))))
    if action=='segment':
        source=p['sources'][0]
        im=read(source['file'])
        if d.get('point'):d['points']=[[*d['point'],1]]
        choices,bad=candidates(im,source,d.get('category') or classify(p['card']),d)
        out=[]
        for name,alpha in choices:
            im.putalpha(alpha)
            thumbnail=im.copy()
            thumbnail.thumbnail((192,172))
            out.append(dict(name=name,file=save(im),thumb=save(thumbnail),**inspect_alpha(alpha)))
        return dict(file=out[0]['file'],choices=out,miss=bad)
    with lock:
        if get(d['id'])['rev']!=d.get('rev'):raise ValueError('项目已更新，请刷新再试')
        if action=='card':return change(p,d['card'])
        if action=='reference':
            src=get(d['upload'],'upload')
            src['view']=d['view']
            p['sources'].append(src)
            return log(p,'添加同款参考图')
        if action=='mark':
            src=p['sources'][int(d['index'])]
            src.update(view=d['view'],kind=d['kind'])
            return log(p,'更新参考图标记')
        if action=='master':
            im=read(p['sources'][0]['file'])
            alpha=mask(d['mask'],im.size)
            glow=mask(d.get('glow'),im.size)
            return set_master(p,master(im,alpha,glow,d.get('clean')),d.get('params',{}))
        if action=='restore':
            old=item(p['masters'],d['mid'])
            return set_master(p,{k:old[k] for k in ('file','mask','glow','edge','white','box','warnings')},dict(restored=old['id']))
        if action=='confirm':return accept_master(p)
        if action=='review':return review(p,d)
        if action=='archive':return package(p)
        if action=='partial':return package(p,False)
    raise ValueError('未知操作')

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def valid(self):
        port=getattr(self.server,'server_port')
        if self.headers.get('Host') not in [f'127.0.0.1:{port}',f'localhost:{port}']:return False
        return self.headers.get('Sec-Fetch-Site','none') in ('same-origin','none')
    def headers_out(self,typ,length,start=0,end=None):
        self.send_response(206 if end is not None else 200)
        self.send_header('Content-Type',typ)
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; script-src 'self'; frame-ancestors 'none'")
        self.send_header('Cache-Control','no-store')
        self.send_header('Accept-Ranges','bytes')
        if end is not None:self.send_header('Content-Range',f'bytes {start}-{end}/{length}')
        self.send_header('Content-Length',str(length if end is None else end-start+1))
        self.end_headers()
    def do_GET(self):
        if not self.valid():return self.send_error(403)
        name=unquote(urlparse(self.path).path[1:]) or 'index.html'
        try:
            if name.startswith('file/'):src=path(name[5:])
            elif name in ['examples/批量导入.xlsx','examples/批量导入.csv','examples/试用记录.csv']:src=ROOT/name
            elif name in ['index.html','app.js','style.css','lamp.png','rooms.png','rooms2.png','wedding.png','icons.js','history.js','studio.js']:src=WEB/name
            else:return self.send_error(404)
            size=src.stat().st_size
            match=re.fullmatch(r'bytes=(\d+)-(\d*)',self.headers.get('Range',''))
            start,end=(int(match[1]),min(size-1,int(match[2] or size-1))) if match else (0,None)
            if start>=size:return self.send_error(416)
            self.headers_out(mimetypes.guess_type(src.name)[0] or 'application/octet-stream',size,start,end)
            with src.open('rb') as stream:
                stream.seek(start)
                left=size-start if end is None else end-start+1
                while left>0:
                    buf=stream.read(min(131072,left))
                    if not buf:break
                    self.wfile.write(buf);left-=len(buf)
        except (ConnectionError,BrokenPipeError):pass
        except (ValueError,OSError):self.send_error(404)
    def do_POST(self):
        if not self.valid() or self.headers.get('X-Studio')!='1':return self.send_error(403)
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<92000000: raise ValueError('文件过大或为空')
            data=self.rfile.read(size)
            action=self.path.split('/')[-1]
            if action=='shutdown':
                if any(j['state']=='处理中' for j in listjobs()):raise ValueError('还有处理中的任务，请先到任务中心查看')
                obj={'stopped':True}
                threading.Timer(.3,self.server.shutdown).start()
            elif action=='upload':
                name=unquote(self.headers.get('X-Name',''))[:180]
                obj=put('upload',dict(id=uid(),name=name,**ingest(data)))
            elif action=='audio':
                ext=self.headers.get('X-Name','').split('.')[-1].lower()
                if ext not in ['mp3','wav','m4a']:raise ValueError('请选择 MP3 / WAV / M4A')
                obj=dict(file=write(data,ext))
            elif action=='table':obj=table(data)
            else:obj=api_action(action,json.loads(data))
            payload=dumps(dict(data=obj))
        except Exception as e:
            if not isinstance(e,ValueError):traceback.print_exc()
            payload=dumps(dict(error=str(e) if isinstance(e,ValueError) else '处理失败，请检查输入文件、网络或配置（'+type(e).__name__+'）'))
        out=payload.encode()
        self.headers_out('application/json; charset=utf-8',len(out))
        self.wfile.write(out)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=8765)
    parser.add_argument('--open',action='store_true')
    args=parser.parse_args()
    url=f'http://127.0.0.1:{args.port}/'
    try:
        http=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    except OSError:
        with request.urlopen(url,timeout=3) as resp:
            if '灯影 AI' not in resp.read(2048).decode('utf8'):raise
        if args.open:webbrowser.open(url)
        sys.exit(0)
    recover()
    threading.Thread(target=worker,daemon=True).start()
    print('Studio '+url,flush=True)
    if args.open:webbrowser.open(url)
    http.serve_forever()
