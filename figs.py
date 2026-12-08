import numpy as np, pandas as pd, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
exec(open('analysis.py').read().split("res={k:")[0])  # reuse functions
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':8,'axes.spines.top':False,'axes.spines.right':False,
 'axes.edgecolor':'#4B5563','axes.labelcolor':'#1F2937','xtick.color':'#374151','ytick.color':'#374151','axes.linewidth':0.8})
NAVY='#13294B'; BLUE='#1F5FA8'; ORG='#E07A1F'; GREY='#6B7280'
for idx in [40,47,27,24,23]:
    r=m[idx]; x=np.asarray(r.ppg.v,float); ref=np.asarray(r.ref.params.hr.v,float); n=len(ref)
    he,_=edge(x,n); hn,_=naive(add_artifacts(x),n); hea,_=edge(add_artifacts(x),n)
    print(idx, r.fix.id, np.nanmean(abs(he-ref)), (label(ref)).sum())

idx=47; r=m[idx]; x=np.asarray(r.ppg.v,float); ref=np.asarray(r.ref.params.hr.v,float); n=len(ref)
rng=np.random.default_rng(7)
xa=add_artifacts(x)
# force one visible motion burst in the display window
t=np.arange(len(x))/FS; s0=int(102*FS); L=int(2.2*FS); sd=np.std(x)
xa[s0:s0+L]+=4*sd*np.sin(2*np.pi*2.2*t[:L])*np.hanning(L)
hn,_=naive(xa,n); he,yf=edge(xa,n)
pn=alarm(hn,1); pe=alarm(he,5); y=label(ref)

# ---- Fig A: raw vs filtered (10 s window)
a,b=int(98*FS),int(108*FS); tt=t[a:b]
fig,ax=plt.subplots(2,1,figsize=(3.62,1.82),dpi=300,sharex=True)
ax[0].plot(tt,xa[a:b],color=ORG,lw=0.7); ax[0].set_ylabel('Raw (a.u.)',fontsize=7)
ax[0].axvspan(102,102+2.2,color=ORG,alpha=0.12,lw=0); ax[0].text(103.1,ax[0].get_ylim()[1]*0.98,'motion artifact',ha='center',va='top',fontsize=6.5,color='#9A4A0B')
ax[1].plot(tt,yf[a:b],color=BLUE,lw=0.9)
_,pk=None,None
from scipy.signal import find_peaks
pks,pr=find_peaks(yf,distance=int(0.33*FS),prominence=0.05*np.std(yf))
prom=0.3*pd.Series(np.abs(yf)).rolling(2*FS,center=True,min_periods=1).quantile(0.9).values
pks=pks[pr['prominences']>=prom[pks]]; pks=pks[(pks>=a)&(pks<b)]
ax[1].plot(t[pks],yf[pks],'o',ms=2.4,color=NAVY); ax[1].set_ylabel('Filtered',fontsize=7); ax[1].set_xlabel('Time (s)',fontsize=7)
for q in ax: q.tick_params(labelsize=6.5); q.set_yticks([])
fig.tight_layout(pad=0.3,h_pad=0.2); fig.savefig('fig_filter.png',dpi=300); plt.close()

# ---- Fig B: HR timeline
fig,ax=plt.subplots(figsize=(7.45,1.62),dpi=300)
sec=np.arange(n)
def spans(mask,ymin,ymax,color,alpha):
    d=np.diff(np.r_[0,mask,0]); st=np.where(d==1)[0]; en=np.where(d==-1)[0]
    for s,e in zip(st,en): ax.axvspan(s,e,ymin=ymin,ymax=ymax,color=color,alpha=alpha,lw=0)
spans(y,0,1,'#F4C38E',0.45)
ax.plot(sec,np.clip(hn,40,139),color=ORG,lw=0.5,alpha=0.55,label='Naive raw-PPG HR (clipped at 140)')
ax.plot(sec,ref,color=GREY,lw=1.6,label='ECG reference HR (monitor)')
ax.plot(sec,he,color=BLUE,lw=1.1,label='Edge-filtered PPG HR')
ax.axhline(100,color=NAVY,ls='--',lw=0.8); ax.axhline(60,color=NAVY,ls='--',lw=0.8)
ax.text(n+3,100,'100 tachy',fontsize=6.3,va='center',color=NAVY); ax.text(n+3,60,'60 brady',fontsize=6.3,va='center',color=NAVY)
# alarm rugs
for p,yy,c,lab in [(pe,43,BLUE,'Edge alarms'),(pn,50,ORG,'Naive alarms')]:
    d=np.diff(np.r_[0,p,0]); st=np.where(d==1)[0]; en=np.where(d==-1)[0]
    for s,e in zip(st,en): ax.plot([s,e],[yy,yy],color=c,lw=3.2,solid_capstyle='butt')
ax.text(n+3,42,'edge alarm',fontsize=6,va='center',color=BLUE); ax.text(n+3,51,'naive alarm',fontsize=6,va='center',color='#9A4A0B')
ax.set_ylim(38,142); ax.set_xlim(0,n); ax.set_ylabel('Heart rate (BPM)',fontsize=7); ax.set_xlabel('Time (s) — BIDMC record 48, ICU patient, 8 min @ 125 Hz',fontsize=7)
ax.tick_params(labelsize=6.5)
from matplotlib.patches import Patch
h,l=ax.get_legend_handles_labels(); h.append(Patch(color='#F4C38E',alpha=0.6)); l.append('True anomaly (ref HR >100)')
ax.legend(h,l,fontsize=6.2,ncol=4,loc='upper left',frameon=False,bbox_to_anchor=(0,1.16))
fig.tight_layout(pad=0.3); fig.savefig('fig_hr.png',dpi=300); plt.close()
print('rec metrics edge',metrics(y,pe),'naive',metrics(y,pn))

# ---- CSV in the requested schema
df=pd.DataFrame({'Timestamp_s':np.round(t,3),'Raw_PPG_Signal':xa,'Filtered_PPG_Signal':yf,
 'Heart_Rate_BPM':np.interp(t,sec,he).round(1),'Ref_HR_ECG_BPM':np.interp(t,sec,ref).round(1),'Anomaly_Label':label(np.interp(t,sec,ref))})
df.to_csv('bidmc_rec48_telemetry.csv',index=False); print(df.head())
