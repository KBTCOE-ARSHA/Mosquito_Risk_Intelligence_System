"""Internal probe. Run only through deployment_audit.py probe."""
import os,sys,time,threading,subprocess,socket,json,statistics
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from concurrent.futures import ThreadPoolExecutor
if Path.cwd()!=Path(os.environ['ARSHA_AUDIT_COPY']) or not Path.cwd().name.startswith('.audit-'):
    raise SystemExit('Disposable copy required')
import requests,psutil
def log(*args): print('AUDIT',*args,flush=True)
host='127.0.0.1'
synthetic='fixture' in sys.argv
live='live' in sys.argv
if 'serve' in sys.argv:
    import uvicorn
    from src import api,main
    class Empty:
        backend_name='audit'
        def count(self):return 0
        def list_all_documents(self):return []
        def similarity_search_with_score(self,*a,**kw):return []
    api.get_vectorstore=Empty
    # Exercise the real empty-candidate branch without loading unused weights.
    reranker=main.CrossEncoderReranker
    main.CrossEncoderReranker=lambda:reranker.__new__(reranker)
    uvicorn.run(api.app,host=host,port=int(sys.argv[-1]),access_log=False)
    sys.exit()
class Fixture(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self):
        self.send_response(200);self.end_headers()
        self.wfile.write(json.dumps({'models':[{'name':self.server.model}]}).encode())
    def do_POST(self):
        self.rfile.read(int(self.headers['content-length']))
        time.sleep(self.server.delay)
        try:
            self.send_response(503);self.end_headers()
        except OSError: pass

def start():
    s=socket.socket();s.bind((host,0));port=s.getsockname()[1];s.close()
    t=time.perf_counter()
    args=['scripts.audit_probe','serve',str(port)] if synthetic else ['uvicorn','src.api:app','--host',host,'--port',str(port),'--no-access-log']
    proc=subprocess.Popen([sys.executable,'-m',*args],
                          stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    base=f'http://{host}:{port}'
    try:
        for _ in range(600):
            if proc.poll()!=None: raise RuntimeError('startup')
            try:
                if requests.get(base+'/health/live',timeout=.5).ok:break
            except requests.RequestException:pass
            time.sleep(.2)
        else: raise TimeoutError()
        log('live_seconds',round(time.perf_counter()-t,2))
        return proc,base,port
    except BaseException:
        proc.kill();proc.wait();raise

def probe():
    fixture=ThreadingHTTPServer((host,0),Fixture)
    fixture.model='absent';fixture.delay=0
    threading.Thread(target=fixture.serve_forever,daemon=True).start()
    os.environ['OLLAMA_BASE_URL']=f'http://{host}:{fixture.server_port}'
    os.environ['LLM_PROVIDER'] = 'ollama'
    from src.llm import OllamaLLM
    llm=OllamaLLM(timeout=.1)
    log('missing',llm.is_available())
    fixture.model=llm.model;fixture.delay=.4
    log('installed',llm.is_available(),'timeout','timed out' in str(llm.generate('test')['error']))
    fixture.delay=0;fixture.model='absent'
    from scripts import bootstrap as b
    b.prepare_structured(True)
    log('fresh',b.failures);b.failures.clear()
    b.prepare_structured(False)
    log('seed',b.failures)
    if not synthetic:
        prep=subprocess.run([sys.executable,'-c',"from scripts import bootstrap as b; b.prepare_retrieval(False,False); from src.vectorstore import ENHANCED_CHROMA_DIR; print('AUDIT vectors',b.chroma_count(ENHANCED_CHROMA_DIR),b.failures)"])
        log('ingestExit',prep.returncode)
    if live:
        os.environ['OLLAMA_BASE_URL']='http://127.0.0.1:11434'
        os.environ['OLLAMA_KEEP_ALIVE']='2m'
    proc,base,port=start()
    def get(path):
        r=requests.get(base+path,timeout=360)
        log(path,r.status_code,r.headers.get('content-type'),r.json().get('pipeline_loaded') if path.startswith('/health') else '-')
        return r
    def post(data,path='/ask',**kw):return requests.post(base+path,json=data,timeout=60,**kw)
    def wait_for_pipeline():
        # Degraded fixtures intentionally never reach full readiness.
        deadline = time.monotonic() + 360
        while time.monotonic() < deadline:
            if requests.get(base+'/health/ready',timeout=5).json()['pipeline_loaded']:
                return
            time.sleep(1)
        raise TimeoutError('Pipeline did not initialize')
    try:
        for path in ['/','/ui','/health/live','/auth/session','/static/app.js','/static/style.css']:get(path)
        log('validation',[post(x).status_code for x in [{},{'question':' '},{'question':'a'*4001},{'question':'a'*66000}]])
        log('report',requests.post(base+'/reports',data={'user_query':'synthetic audit'},timeout=10).status_code)
        fixture.model=llm.model
        get('/health/ready')
        fixture.model='absent'
        get('/health')
        wait_for_pipeline()
        t=time.perf_counter()
        first=requests.post(base+'/ask',json={'question':'Hello'},timeout=360)
        cid=first.json().get('conversation_id')
        log('cold',first.status_code,round(time.perf_counter()-t,2))
        get('/health/ready')
        browser=subprocess.run(['node','tests/deployment_browser.cjs',str(port)],timeout=600)
        log('browserExit',browser.returncode)
        browser.check_returncode()
        if live:
            for row in Path('logs/ask_timing.jsonl').read_text().splitlines():
                item=json.loads(row)
                log('trace',item['route'],item['total_ms'],[(m['success'],m['duration_ms'],m['load_ms']) for m in item['model_calls']])
            return
    finally:proc.kill();proc.wait()
    proc,base,port=start()
    try:
        wait_for_pipeline()
        r=requests.post(base+'/ask',json={'question':'Hello','conversation_id':cid},timeout=360)
        log('restart',r.status_code,r.json().get('conversation_reset'),b.table_rows(Path('data/structured/reports.db'),'citizen_reports'))
        get('/health/ready')
        ps=psutil.Process(proc.pid)
        def one(i):
            t=time.perf_counter()
            try:r=post({'question':'List available demo hotspots.'})
            except requests.Timeout:return 0,60000
            return r.status_code,round(1000*(time.perf_counter()-t),1)
        for n in (1,2,5,10):
            if psutil.virtual_memory().available<650*1024**2:break
            ps.cpu_percent()
            with ThreadPoolExecutor(n) as pool:sample=list(pool.map(one,range(n)))
            log('load',n,sample,'median',statistics.median(x[1] for x in sample),'cpu',ps.cpu_percent(),'MiB',ps.memory_info().rss//2**20)
            if any(s!=200 for s,_ in sample):break
        log('recovery',one(0))
        for i in range(31):
            r=post({'question':'Hello'})
            if r.status_code==429:
                log('limited',i,r.headers.get('Retry-After'));break
    finally:proc.kill();proc.wait()
    fixture.shutdown();fixture.server_close()
    log('timings',len(Path('logs/ask_timing.jsonl').read_text().splitlines()))
if __name__=='__main__':probe()
