import scipy.io as sio, numpy as np, pandas as pd, time, json
from scipy.signal import firwin, filtfilt, find_peaks, medfilt
m=sio.loadmat('bidmc_data.mat',squeeze_me=True,struct_as_record=False)['data']
FS=125
LO,HI=60,100
rng=np.random.default_rng(42)

def label(hr): return ((hr>HI)|(hr<LO)).astype(int)

def beats_to_hr(peaks, n_sec, clean):
    t=peaks[1:]/FS; ppi=np.diff(peaks)/FS
    if clean:
        ok=(ppi>0.3)&(ppi<1.5)
        med=pd.Series(ppi).rolling(9,center=True,min_periods=1).median().values
        ok&=np.abs(ppi-med)<0.2*med
        t,ppi=t[ok],ppi[ok]
    hr=np.full(n_sec,np.nan)
    if len(t)<2: return hr
    inst=60/ppi
    sec=np.arange(n_sec)
    if clean:
        s=pd.Series(inst,index=t)
        # 8-s window median per second
        for k in sec:
            w=inst[(t>k-8)&(t<=k)]
            if len(w)>=3: hr[k]=np.median(w)
        hr=pd.Series(hr).ffill().bfill().values
    else:
        hr=np.interp(sec,t,inst)  # instantaneous, last-beat
    return hr

def naive(x,n_sec):
    y=x-np.mean(x)
    pk,_=find_peaks(y,distance=int(0.25*FS))
    return beats_to_hr(pk,n_sec,False),y

B=firwin(301,[0.5,5.0],pass_zero=False,fs=FS)  # FIR band-pass
def edge(x,n_sec):
    y=filtfilt(B,[1.0],x)
    y=np.convolve(y,np.ones(5)/5,'same')   # 5-tap moving average (MAC)
    prom=0.3*pd.Series(np.abs(y)).rolling(2*FS,center=True,min_periods=1).quantile(0.9).values
    pk,pr=find_peaks(y,distance=int(0.33*FS),prominence=0.05*np.std(y))
    pk=pk[pr['prominences']>=prom[pk]]
    return beats_to_hr(pk,n_sec,True),y

def alarm(hr,persist):
    raw=label(np.nan_to_num(hr,nan=80))
    if persist<=1: return raw
    # require condition held for `persist` consecutive seconds (debounce)
    run=np.zeros_like(raw); c=0
    for i,v in enumerate(raw):
        c=c+1 if v else 0; run[i]=1 if c>=persist else 0
    return run

def add_artifacts(x):
    x=x.copy(); n=len(x); t=np.arange(n)/FS; sd=np.std(x)
    x+=0.8*sd*np.sin(2*np.pi*0.15*t)                    # baseline wander (respiration-like)
    x+=0.15*sd*rng.standard_normal(n)                    # broadband sensor noise
    for _ in range(12):                                  # motion bursts: 1-4 s, 2-5x amplitude
        s=rng.integers(0,n-5*FS); L=int(rng.uniform(1,4)*FS)
        x[s:s+L]+=rng.uniform(2,5)*sd*np.sin(2*np.pi*rng.uniform(1.5,4)*t[:L]+rng.uniform(0,6))*np.hanning(L)
    return x

def metrics(y,p):
    tp=int(((y==1)&(p==1)).sum()); fp=int(((y==0)&(p==1)).sum())
    fn=int(((y==1)&(p==0)).sum()); tn=int(((y==0)&(p==0)).sum())
    return dict(tp=tp,fp=fp,fn=fn,tn=tn)
def summ(c):
    sen=c['tp']/max(c['tp']+c['fn'],1); pre=c['tp']/max(c['tp']+c['fp'],1); fpr=c['fp']/max(c['fp']+c['tn'],1)
    return dict(sensitivity=sen,precision=pre,fpr=fpr,f1=2*sen*pre/max(sen+pre,1e-9),specificity=1-fpr)
def events(p):
    return int(((np.diff(np.r_[0,p]))==1).sum())

res={k:dict(tp=0,fp=0,fn=0,tn=0) for k in ['naive_clean','edge_clean','naive_art','edge_art']}
fa={k:0 for k in res}; mae={k:[] for k in res}; tsec=0; anom=0; ptime=[]
per=[]
for i,r in enumerate(m):
    x=np.asarray(r.ppg.v,float); hrref=np.asarray(r.ref.params.hr.v,float)
    n_sec=len(hrref); y=label(hrref); tsec+=n_sec; anom+=y.sum()
    xa=add_artifacts(x)
    for tag,sig in [('clean',x),('art',xa)]:
        hn,_=naive(sig,n_sec); t0=time.perf_counter(); he,_=edge(sig,n_sec); ptime.append(time.perf_counter()-t0) if tag=='clean' else None
        pn=alarm(hn,1); pe=alarm(he,5)
        for k,h,p in [('naive_'+tag,hn,pn),('edge_'+tag,he,pe)]:
            c=metrics(y,p); [res[k].__setitem__(z,res[k][z]+c[z]) for z in c]
            fp_ev=events(p&(1-y)) ; fa[k]+=fp_ev
            mae[k].append(np.nanmean(np.abs(h-hrref)))
    per.append(dict(id=str(r.fix.id),mean_hr=float(hrref.mean()),anom_s=int(y.sum())))
hours=tsec/3600
out=dict(n_records=len(m),n_subjects=len(set(p['id'] for p in per)),hours=hours,seconds=tsec,anom_seconds=int(anom),
 tachy_s=int(sum(((np.asarray(r.ref.params.hr.v)>HI)).sum() for r in m)),brady_s=int(sum(((np.asarray(r.ref.params.hr.v)<LO)).sum() for r in m)),
 ms_per_record=float(np.mean(ptime)*1000))
for k in res:
    out[k]=dict(**summ(res[k]),**res[k],false_alarms_per_hr=fa[k]/hours,hr_mae=float(np.nanmean(mae[k])))
print(json.dumps(out,indent=1))
json.dump(out,open('results.json','w'),indent=1)
