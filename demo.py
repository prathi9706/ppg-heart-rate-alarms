exec(open('analysis.py').read().split("res={k:")[0])  # load the pipeline functions
r = m[47]                                    # record 48
x = np.asarray(r.ppg.v, float); ref = np.asarray(r.ref.params.hr.v, float)
n = len(ref); xa = add_artifacts(x)
print("1. Loaded", len(x), "samples at", FS, "Hz =", len(x)/FS, "seconds")
hn, _ = naive(xa, n);  he, yf = edge(xa, n)
print("2. Naive HR error :", round(np.nanmean(abs(hn-ref)),1), "BPM")
print("3. Edge  HR error :", round(np.nanmean(abs(he-ref)),1), "BPM")
y = label(ref); pn = alarm(hn,1); pe = alarm(he,5)
print("4. True anomaly seconds:", y.sum(), "of", n)
for name,p in [("Naive",pn),("Edge",pe)]:
    s = summ(metrics(y,p))
    print(f"5. {name}: sensitivity={s['sensitivity']:.2f} precision={s['precision']:.2f} FPR={s['fpr']:.2f}")
