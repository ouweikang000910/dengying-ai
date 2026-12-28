"""Windows user-scoped storage for the local studio. Never return secrets to the UI."""
import ctypes as ct
from ctypes import wintypes as wt

class Blob(ct.Structure):
    _fields_=[('size',wt.DWORD),('data',ct.c_void_p)]

def protect_bytes(raw, *, decrypt=False):
    buffer=ct.create_string_buffer(raw)
    src=Blob(len(raw),ct.addressof(buffer))
    dst=Blob()
    fun=ct.windll.crypt32.CryptUnprotectData if decrypt else ct.windll.crypt32.CryptProtectData
    fun.argtypes=[ct.POINTER(Blob),ct.c_void_p,ct.c_void_p,ct.c_void_p,ct.c_void_p,wt.DWORD,ct.POINTER(Blob)]
    if not fun(ct.byref(src),None,None,None,None,1,ct.byref(dst)):
        raise OSError('无法读取本机凭据，请用保存凭据时的 Windows 用户启动。')
    try:
        return ct.string_at(dst.data,dst.size)
    finally:
        ct.windll.kernel32.LocalFree(ct.c_void_p(dst.data))

if __name__=='__main__':
    import sys,base64,msvcrt
    from pathlib import Path
    target=Path(__file__).resolve().parent/'.env'
    replace='--replace' in sys.argv[1:]
    if target.exists() and not replace:sys.exit('配置文件已存在，未覆盖')
    print('请粘贴百炼 API Key 后按回车。输入不回显，按 Ctrl+C 可取消。',flush=True)
    key=''
    while True:
        ch=msvcrt.getwch()
        if ch in ('\r','\n'):break
        if ch=='\x03':sys.exit(1)
        if ch=='\b':key=key[:-1]
        elif ch.isprintable():key+=ch
    if not key.startswith('sk-') or not 20<len(key)<500:sys.exit('Invalid input')
    data=protect_bytes(key.encode('ascii'))
    if protect_bytes(data,decrypt=True)!=key.encode('ascii'):sys.exit('Verification failed')
    lines=['WORKSPACE_ID=','IMAGE_MODEL=qwen-image-3.0','IMAGE_PRICE=0.18','IMAGE_INPUT_PRICE=0.02']
    if target.exists():
        lines=[line for line in target.read_text('utf-8-sig').splitlines() if line.split('=',1)[0].strip() not in ('DASHSCOPE_API_KEY','DASHSCOPE_KEY_DPAPI')]
    lines.insert(0,'DASHSCOPE_KEY_DPAPI='+base64.b64encode(data).decode('ascii'))
    tmp=target.with_suffix('.dpapi-tmp')
    with tmp.open('x',encoding='utf-8') as f:
        f.write('\n'.join(lines)+'\n')
    tmp.replace(target)
    print('已加密保存。请停止工作台服务并重新启动。',flush=True)
