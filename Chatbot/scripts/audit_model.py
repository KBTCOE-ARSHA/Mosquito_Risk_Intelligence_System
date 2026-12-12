"""Opt-in local Ollama diagnostic. Only fixed synthetic prompts and default tag."""
import concurrent.futures, statistics, time
import requests, psutil

BASE='http://127.0.0.1:11434'
MODEL='llama3.2:3b'
def request(_):
    start=time.perf_counter()
    try:
        with requests.Session() as s:
            s.trust_env=False
            r=s.post(BASE+'/api/generate',json={'model':MODEL,'prompt':'Write the number two in words.',
                'stream':False,'keep_alive':'2m','options':{'num_ctx':8192,'num_predict':16,'temperature':0.1}},timeout=50)
            item=r.json()
            return (r.status_code, bool(item.get('response','').strip()),round((time.perf_counter()-start)*1000),
                    round(item.get('load_duration',0)/1e6),round(item.get('eval_duration',0)/1e6))
    except requests.Timeout:return ('timeout',False,50000,0,0)
    except (requests.RequestException,ValueError):return ('error',False,0,0,0)

if __name__=='__main__':
    for n in (1,1,2,5,10):
        if psutil.virtual_memory().available < (3000 if n==1 else 2200)*2**20:
            print('AUDIT stopped at memory guard before',n);break
        psutil.cpu_percent()
        with concurrent.futures.ThreadPoolExecutor(n) as workers:
            sample=list(workers.map(request,range(n)))
        print('AUDIT generation',n,sample,'median',statistics.median(x[2] for x in sample),'host_cpu',psutil.cpu_percent(),flush=True)
        with requests.Session() as s:
            s.trust_env=False
            for m in s.get(BASE+'/api/ps',timeout=5).json().get('models',[]):
                if m.get('name')==MODEL:print('AUDIT resident MiB / VRAM MiB',m.get('size',0)//2**20,m.get('size_vram',0)//2**20)
        if any(not x[1] or x[2]>35000 for x in sample):break
