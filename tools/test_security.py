"""Offline regression checks: signed admin sessions, URL privacy and draft routing."""
import ast
import hashlib
import hmac
import json
import time
import urllib.parse
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from etaqdimot import miniapp
from types import SimpleNamespace as N
root=Path(__file__).resolve().parents[1]
tree=ast.parse((root/'app.py').read_text())
nodes={}
for n in tree.body:
    if isinstance(n,ast.FunctionDef): nodes[n.name]=n
    elif isinstance(n,ast.If) and isinstance(n.test,ast.Name) and n.test.id=='bot':
        for f in n.body:
            if isinstance(f,ast.FunctionDef):
                f.decorator_list=[]; nodes[f.name]=f
ns=dict(security_event=lambda _:None,L=lambda uid,text:text,miniapp=miniapp,hashlib=hashlib,hmac=hmac,json=json,time=time,urllib=urllib,BOT_TOKEN='local-test-token',
        ADMIN_IDS={17},MINIAPP_URL='https://example.test/bot/index.html',MINIAPP_VERSION='1',API_URL='',
        _b36=lambda v:str(v),dash_data=lambda:{'e':'20261230','n':[1]*90,'s':[2]*90,'a':[1]*90,
          'ap':[1,2,3],'t':52,'b':4,'c':119,'r':1,'ts':105,'nt':1,'sd':2,'ad':1,'z':'0900','fb':[0]*7})
names=['valid_api_url','verify_init_data','analytics_webapp_url','is_private','is_admin_msg','cb_draft']
exec(compile(ast.Module(body=[nodes[n] for n in names],type_ignores=[]),'<isolated security>','exec'),ns)
def signed(uid=17, age=0):
    fields={'auth_date':str(int(time.time())-age),'user':json.dumps({'id':uid}),'query_id':'test'}
    check='\n'.join(f'{k}={v}' for k,v in sorted(fields.items()))
    secret=hmac.new(b'WebAppData',ns['BOT_TOKEN'].encode(),hashlib.sha256).digest()
    fields['hash']=hmac.new(secret,check.encode(),hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(fields)
verify=ns['verify_init_data']
assert verify(signed())==17
assert verify(signed(18)) is None
assert verify(signed(age=86401)) is None
assert verify(signed(age=-3600)) is None
assert verify(signed()+'&user=bad') is None
assert verify(signed()+'&hash=bad') is None
assert verify('x'*8193) is None
assert verify(signed().replace('query_id=test','query_id=changed')) is None
for v in ['http://example.test','https://x:p@example.test','https://example.test?a=1','https://example.test#x','https://','']:
    assert not ns['valid_api_url'](v)
assert ns['valid_api_url']('https://example.test/api')
url=ns['analytics_webapp_url']()
q=urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
assert 'u' not in q and 'n' in q and 't' in q and 'api' not in q
ns['API_URL']='https://backend.example.test'
q=urllib.parse.parse_qs(urllib.parse.urlsplit(ns['analytics_webapp_url']()).query)
assert 'u' not in q and q['api']==['https://backend.example.test']
for typ,expected in [('private',True),('group',False),('supergroup',False)]:
    assert ns['is_admin_msg'](N(from_user=N(id=17),chat=N(type=typ,id=17)))==expected
# A stale panel or blocked account cannot modify the new/current draft.
draft={'topic':'Topic','chat_id':17,'panel_msg_id':100,'step':None}
acks=[]; ns.update(get_draft=lambda _:draft,ack=lambda *a,**k:acks.append((a,k)),
                    is_banned=lambda _:False,cb_flood_ok=lambda _:True)
def call(mid,action='author',typ='private'):
    return N(from_user=N(id=17),message=N(chat=N(id=17,type=typ),message_id=mid),data='draft:'+action)
ns['cb_draft'](call(99)); assert draft['step'] is None and acks
ns['is_banned']=lambda _:True
ns['cb_draft'](call(100)); assert draft['step'] is None
ns['is_banned']=lambda _:False
ns['cb_draft'](call(100,typ='group')); assert draft['step'] is None
print('PASS: signed admin sessions, invalid/expired/future sessions, private admin commands, URL privacy, stale/blocked draft callbacks')
