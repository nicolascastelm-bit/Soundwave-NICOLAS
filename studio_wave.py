import tkinter as tk
from tkinter import ttk,filedialog,messagebox
import numpy as np
import sounddevice as sd
import soundfile as sf
import threading, subprocess, sys, pathlib, json
from scipy.signal import butter,sosfilt,resample_poly
from math import gcd
SR=44100
tracks=[]
root=tk.Tk(); root.title("Studio Wave V1 — Studio musical"); root.geometry("1180x760"); root.configure(bg="#151824")
style=ttk.Style(); style.theme_use("clam"); style.configure(".",background="#222637",foreground="#eeeeff",fieldbackground="#303548"); style.configure("TButton",padding=7)
status=tk.StringVar(value="Prêt"); key=tk.StringVar(value="La"); mode=tk.StringVar(value="Mineur"); strength=tk.DoubleVar(value=.8); speed=tk.DoubleVar(value=.7)
def report(e): messagebox.showerror("Studio Wave",str(e))
def stereo(x):
    return np.repeat(x[:,None],2,axis=1) if x.ndim==1 else x[:,:2]
def load(p):
    x,s=sf.read(p,dtype="float32",always_2d=True); g=gcd(s,SR)
    return stereo(resample_poly(x,SR//g,s//g,axis=0)).astype("float32")
def add(x,name):
    tracks.append(dict(name=name,x=x,offset=0,volume=1.,pan=0.,mute=False,solo=False)); refresh(); listing.selection_set(len(tracks)-1)
def selected():
    s=listing.curselection()
    if not s: raise ValueError("Sélectionnez une piste.")
    return tracks[s[0]]
def import_audio():
    for p in filedialog.askopenfilenames(filetypes=[("Audio","*.wav *.flac *.mp3 *.ogg *.aiff"),("Tous","*")]):
        try:add(load(p),pathlib.Path(p).stem)
        except Exception as e:report(e)
def refresh():
    listing.delete(0,tk.END); canvas.delete("all")
    duration=max([len(t["x"])/SR+t["offset"] for t in tracks]+[10]); w=max(canvas.winfo_width(),650); scale=(w-20)/duration
    for i,t in enumerate(tracks):
        listing.insert(tk.END,t["name"]); y=30+i*65; x0=10+t["offset"]*scale; width=len(t["x"])/SR*scale
        c=["#9b79ff","#42b6eb","#30c8a0","#e77ab6"][i%4]
        canvas.create_rectangle(x0,y,x0+width,y+55,fill="#303548",outline=c)
        a=t["x"]; step=max(1,len(a)//max(1,int(width)))
        for j in range(0,len(a),step):
            v=min(1,float(np.max(np.abs(a[j:j+step])))); xx=x0+j/SR*scale
            canvas.create_line(xx,y+27-v*24,xx,y+27+v*24,fill=c)
        canvas.create_text(x0+5,y+5,text=t["name"],anchor="nw",fill="white")
    canvas.configure(scrollregion=(0,0,w,max(400,40+65*len(tracks))))
def mix():
    active=[t for t in tracks if not t["mute"] and (not any(q["solo"] for q in tracks) or t["solo"])]
    n=max([int(t["offset"]*SR)+len(t["x"]) for t in active]+[1]); out=np.zeros((n,2),np.float32)
    for t in active:
        a=int(t["offset"]*SR); p=t["pan"]; out[a:a+len(t["x"])]+=t["x"]*t["volume"]*np.array([min(1,1-p),min(1,1+p)])
    return out
def play():
    try:sd.play(np.clip(mix(),-1,1),SR);status.set("Lecture")
    except Exception as e:report(e)
def stop():sd.stop();status.set("Arrêt")
def export():
    p=filedialog.asksaveasfilename(defaultextension=".wav",filetypes=[("WAV","*.wav"),("FLAC","*.flac")])
    if p:
        x=mix(); x=x/max(1,np.max(np.abs(x))); sf.write(p,x,SR,subtype="PCM_24");status.set("Export terminé")
def update_controls(e=None):
    try:
        t=selected()
        for v,k in [(volume,"volume"),(pan,"pan"),(offset,"offset"),(mute,"mute"),(solo,"solo")]:v.set(t[k])
    except:pass
def apply():
    try:
        t=selected(); t.update(volume=volume.get(),pan=pan.get(),offset=max(0,offset.get()),mute=mute.get(),solo=solo.get()); i=tracks.index(t) if False else listing.curselection()[0];refresh();listing.selection_set(i)
    except Exception as e:report(e)
def effect(kind):
    try:
        t=selected(); x=t["x"].copy()
        if kind=="Égaliseur": x=sosfilt(butter(2,90,fs=SR,btype="highpass",output="sos"),x,axis=0)
        elif kind=="Compresseur":
            a=np.abs(x); x=np.sign(x)*np.where(a>.25,.25+(a-.25)/4,a)
        elif kind=="Réverbération":
            for delay,g in [(0.07,.23),(.13,.14),(.21,.08)]:
                d=int(delay*SR); x[d:]+=t["x"][:-d]*g if d<len(x) else 0
        elif kind=="Normaliser":x=x*.95/max(1e-8,np.max(np.abs(x)))
        elif kind=="Limiteur":x=np.clip(x,-.95,.95)
        add(x.astype("float32"),t["name"]+" — "+kind)
    except Exception as e:report(e)
def async_job(label,fn):
    status.set(label)
    def run():
        try:
            result=fn();root.after(0,lambda:done(result))
        except Exception as e:root.after(0,lambda err=str(e): (status.set("Erreur"),report(err)))
    def done(result):
        for x,n in result:add(x,n)
        status.set("Traitement terminé")
    threading.Thread(target=run,daemon=True).start()
def tune():
    try:
        t=selected(); x=t["x"].copy(); name=t["name"]; tonic=["Do","Do#","Ré","Ré#","Mi","Fa","Fa#","Sol","Sol#","La","La#","Si"].index(key.get()); intervals=[0,2,3,5,7,8,10] if mode.get()=="Mineur" else [0,2,4,5,7,9,11]; amount=strength.get(); responsiveness=speed.get()
        def job():
            import librosa
            y=x.mean(axis=1); hop=256
            f,voiced,_=librosa.pyin(y,fmin=65,fmax=1000,sr=SR,frame_length=2048,hop_length=hop)
            notes=np.array([n for n in range(24,100) if (n-tonic)%12 in intervals]); shifts=np.zeros(len(f))
            for i,v in enumerate(f):
                if np.isfinite(v):
                    m=69+12*np.log2(v/440); shifts[i]=(notes[np.argmin(abs(notes-m))]-m)*amount
            for i in range(1,len(shifts)):shifts[i]=responsiveness*shifts[i]+(1-responsiveness)*shifts[i-1]
            # granular overlap-add, local pitch shift on voiced segments
            out=np.zeros(len(y)); weights=np.zeros(len(y)); block=4096; stride=2048
            for a in range(0,len(y),stride):
                b=min(len(y),a+block); seg=y[a:b]; shift=float(np.median(shifts[a//hop:max(a//hop+1,b//hop)]))
                if len(seg)>=512 and abs(shift)>.03:seg=librosa.effects.pitch_shift(seg,sr=SR,n_steps=shift,n_fft=512,hop_length=128)
                win=np.hanning(len(seg)+2)[1:-1];out[a:b]+=seg*win;weights[a:b]+=win
            return [(stereo((out/np.maximum(weights,1e-8)).astype("float32")),name+" — Correction vocale")]
        async_job("Correction vocale en cours…",job)
    except Exception as e:report(e)
def separate():
    try:
        t=selected(); x=t["x"].copy(); name=t["name"]
        def job():
            import tempfile
            with tempfile.TemporaryDirectory() as d:
                p=pathlib.Path(d)/"source.wav";sf.write(p,x,SR)
                subprocess.run([sys.executable,"-m","demucs","-d","cpu","-o",d,str(p)],check=True)
                return [(load(q),name+" — "+{"vocals":"Voix","drums":"Batterie","bass":"Basse","other":"Autres"}.get(q.stem,q.stem)) for q in pathlib.Path(d).glob("htdemucs/source/*.wav")]
        async_job("Séparation IA en cours (plusieurs minutes)…",job)
    except Exception as e:report(e)
start=tk.DoubleVar(value=0); end=tk.DoubleVar(value=2)
def clean():
    try:
        t=selected();a=int(start.get()*SR);b=min(len(t["x"]),int(end.get()*SR))
        if a<0 or b<=a:raise ValueError("Intervalle invalide.")
        if not messagebox.askyesno("Autorisation","Confirmez que vous avez le droit de modifier cet audio."):return
        x=t["x"].copy(); seg=x[a:b].copy(); mid=seg.mean(axis=1,keepdims=True); fade=np.ones(len(seg)); n=min(441,len(seg)//2)
        if n:fade[:n]=np.linspace(0,1,n);fade[-n:]=np.linspace(1,0,n)
        x[a:b]-=mid*fade[:,None];add(x,t["name"]+" — Tag atténué")
    except Exception as e:report(e)
recording=[];stream=None
def record():
    global stream,recording
    try:
        if stream is not None:return
        recording=[];stream=sd.InputStream(samplerate=SR,channels=1,callback=lambda data,*args:recording.append(data.copy()));stream.start();status.set("Enregistrement…")
    except Exception as e:stream=None;report(e)
def end_record():
    global stream
    if stream is not None:
        stream.stop();stream.close();stream=None
        if recording:add(stereo(np.concatenate(recording)),"Prise micro")
        status.set("Prise terminée")
def cut():
    try:
        t=selected();a=int(start.get()*SR);b=int(end.get()*SR)
        if not 0<=a<b<=len(t["x"]):raise ValueError("Intervalle invalide")
        add(t["x"][a:b].copy(),t["name"]+" — Extrait")
    except Exception as e:report(e)
def delete():
    try:tracks.pop(listing.curselection()[0]);refresh()
    except:pass
def save():
    p=filedialog.asksaveasfilename(defaultextension=".swave.npz")
    if p:
        meta=[{k:v for k,v in t.items() if k!="x"} for t in tracks];np.savez_compressed(p,meta=json.dumps(meta),**{"a"+str(i):t["x"] for i,t in enumerate(tracks)});status.set("Projet sauvegardé")
def open_project():
    p=filedialog.askopenfilename(filetypes=[("Studio Wave","*.npz")])
    if p:
        try:
            with np.load(p,allow_pickle=False) as z:
                new=[dict(t,x=z["a"+str(i)]) for i,t in enumerate(json.loads(str(z["meta"])))]
            tracks[:]=new;refresh()
        except Exception as e:report(e)
def bar(parent,items):
    f=ttk.Frame(parent);f.pack(fill="x",pady=3)
    for name,fn in items:ttk.Button(f,text=name,command=fn).pack(side="left",padx=2)
    return f
ttk.Label(root,text="STUDIO WAVE  /  STUDIO MUSICAL",font=("Arial",22,"bold")).pack(anchor="w",padx=12,pady=10)
bar(root,[("Importer",import_audio),("Ouvrir projet",open_project),("Sauvegarder",save),("▶ Lecture",play),("■ Arrêt",stop),("● Enregistrer",record),("Fin de prise",end_record),("Exporter",export)])
main=ttk.Frame(root);main.pack(fill="both",expand=True,padx=10)
listing=tk.Listbox(main,width=24,bg="#222637",fg="white",exportselection=False);listing.pack(side="left",fill="y");listing.bind("<<ListboxSelect>>",update_controls)
scroll=ttk.Scrollbar(main);scroll.pack(side="right",fill="y")
canvas=tk.Canvas(main,bg="#151824",highlightthickness=0,yscrollcommand=scroll.set);canvas.pack(side="left",fill="both",expand=True);scroll.configure(command=canvas.yview);canvas.bind("<Configure>",lambda e:refresh())
volume=tk.DoubleVar(value=1);pan=tk.DoubleVar();offset=tk.DoubleVar();mute=tk.BooleanVar();solo=tk.BooleanVar()
f=ttk.Frame(root);f.pack(fill="x")
for label,v in [("Volume (0–2)",volume),("Panoramique (-1 à 1)",pan),("Départ (s)",offset),("Début sélection (s)",start),("Fin (s)",end)]:
    ttk.Label(f,text=label).pack(side="left",padx=3);ttk.Entry(f,textvariable=v,width=6).pack(side="left")
for label,v in [("Muet",mute),("Solo",solo)]:ttk.Checkbutton(f,text=label,variable=v).pack(side="left")
ttk.Button(f,text="Appliquer",command=apply).pack(side="left")
bar(root,[("Extraire",cut),("Supprimer piste",delete),("Atténuer tag central",clean),("Séparer par IA",separate)])
bar(root,[(k,lambda k=k:effect(k)) for k in ["Égaliseur","Compresseur","Réverbération","Normaliser","Limiteur"]])
f=ttk.Frame(root);f.pack(fill="x",pady=6)
ttk.Label(f,text="Correction vocale :").pack(side="left")
ttk.Combobox(f,textvariable=key,values=["Do","Do#","Ré","Ré#","Mi","Fa","Fa#","Sol","Sol#","La","La#","Si"],width=5,state="readonly").pack(side="left")
ttk.Combobox(f,textvariable=mode,values=["Mineur","Majeur"],width=8,state="readonly").pack(side="left")
for label,v in [("Intensité",strength),("Rapidité",speed)]:ttk.Label(f,text=label).pack(side="left");ttk.Scale(f,from_=.05,to=1,variable=v).pack(side="left")
ttk.Button(f,text="Corriger la voix",command=tune).pack(side="left")
ttk.Label(root,textvariable=status).pack(anchor="w",padx=10,pady=6)
root.mainloop()
