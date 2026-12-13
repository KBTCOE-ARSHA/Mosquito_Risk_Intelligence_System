"""Diagnostic integration cases, invoked by scripts/deployment_audit.py edges."""
import os, socket, time, threading, json
from pathlib import Path
from types import SimpleNamespace
if Path.cwd()!=Path(os.environ['ARSHA_AUDIT_COPY']) or not Path.cwd().name.startswith('.audit-'):
    raise SystemExit('Disposable copy required')
import requests, uvicorn
from src import api, request_timing
from scripts import bootstrap
from unittest.mock import patch

def main():
    with patch.object(bootstrap,'ollama_models',return_value={api.OllamaLLM().model}), \
         patch('requests.post',return_value=SimpleNamespace(status_code=503)), \
         patch.object(bootstrap,'report') as report:
        bootstrap.prepare_ollama(False)
        assert report.call_args.args == ('WARN', 'ollama warm-up', 'generation returned HTTP 503')
        print('AUDIT warmup503',report.call_args.args[0])
    completed=threading.Event()
    def delayed(*args,**kwargs):
        time.sleep(.6)
        completed.set()
        return dict(answer='synthetic',metadata={},sources=[])
    api._answer_with_pipeline=delayed
    api._health_store=SimpleNamespace(count=lambda:1,backend_name='fixture')
    api._check_ollama=lambda:dict(ok=True,model='fixture')
    bootstrap.prepare_structured(False)
    os.environ['ARSHA_PRELOAD_PIPELINE']='0'
    sock=socket.socket()
    sock.bind(('127.0.0.1',0))
    base='http://127.0.0.1:'+str(sock.getsockname()[1])
    server=uvicorn.Server(uvicorn.Config(api.app,access_log=False))
    thread=threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:break
            time.sleep(.05)
        ready=requests.get(base+'/health/ready',timeout=5)
        print('AUDIT readiness',ready.status_code,ready.json()['pipeline_loaded'])
        assert ready.status_code == 503 and not ready.json()['pipeline_loaded']
        assert ready.json()['structured_data_ready']
        api._pipeline=SimpleNamespace(vectorstore=api._health_store)
        assert requests.get(base+'/health/ready',timeout=5).status_code == 200
        try:
            requests.post(base+'/ask',json={'question':'test'},timeout=.2)
        except requests.Timeout:
            print('AUDIT timed-out-client-worker-completed',completed.wait(3))
        time.sleep(.3)
        api._answer_with_pipeline=lambda *a,**kw:dict(metadata={},sources=[])
        r=requests.post(base+'/ask',json={'question':'test'},timeout=5)
        time.sleep(.3)
        records = [json.loads(x) for x in request_timing._LOG.read_text().splitlines()]
        matched = [row for row in records if row['request_id'] == r.headers.get('X-Request-ID')]
        assert len(matched) == 1 and matched[0]['status'] == r.status_code == 500
        assert matched[0]['failure'] == 'response_validation'
        print('AUDIT serialization', r.status_code, matched[0]['status'], matched[0]['failure'])
        api._answer_with_pipeline=lambda *a,**kw:dict(answer='synthetic',metadata={},sources=[])
        print('AUDIT recovery',requests.post(base+'/ask',json={'question':'test'},timeout=5).status_code)
        print('AUDIT redirect',requests.post(base+'/ask/',json={'question':'test'},allow_redirects=False,timeout=5).status_code)
        print('AUDIT cors',[requests.options(base+'/ask',headers={'Origin':origin,'Access-Control-Request-Method':'POST'},timeout=5).status_code
                            for origin in ('http://localhost:8000','https://other.invalid')])
    finally:
        server.should_exit=True
        thread.join(5)
if __name__=='__main__':main()
