# Artifact-Robust Heart-Rate Alarms from PPG

Detects tachycardia (>100 BPM) and bradycardia (<60 BPM) from pulse oximeter (PPG) signals.

![Heart rate and alarms](images/fig_hr.png)

## Method
FIR band-pass (0.5-5 Hz), moving average, prominence-based beat detection, outlier rejection, 8 s median heart rate and a 5 s alarm persistence rule.

## Results (53 recordings, 7.1 hours)
| Metric | Naive baseline | Pipeline | Pipeline with simulated artifacts |
| --- | --- | --- | --- |
| False positive rate | 37.0% | 1.2% | 1.4% |
| Precision | 33.7% | 94.0% | 92.6% |
| Sensitivity | 92.1% | 88.2% | 87.8% |
| Heart-rate error (BPM) | 26.3 | 2.1 | 2.4 |

## Limitations
- Offline analysis: `filtfilt` and centred windows use future samples, so this is not yet a real-time implementation.
- Motion artifacts are simulated.
- Very little bradycardia in the data (206 s).

## Run
Get the BIDMC PPG and Respiration Dataset from PhysioNet and place `bidmc_data.mat` in this folder.

    pip install -r requirements.txt
    python analysis.py
    python demo.py

## Team
Janani R, Prathiksha M, Dinesh Kumar M (SRMIST).
My part: [fill in]
