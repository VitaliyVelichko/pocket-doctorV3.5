
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form, Request, Query, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer
from fastapi.responses import FileResponse, PlainTextResponse, Response
from pydantic import BaseModel
import os, json, hashlib, time, uuid, base64, hmac, datetime, re, statistics, smtplib, math

# Optional libs
try:
    from pypdf import PdfReader
    _pdf_ok = True
except Exception:
    _pdf_ok = False

try:
    import pydicom
    _dicom_ok = True
except Exception:
    _dicom_ok = False

try:
    import requests as _requests
    _requests_ok = True
except Exception:
    _requests_ok = False

# Optional OpenAI
OPENAI_MODEL = os.environ.get("OPENAI_MODEL","gpt-4o-mini")
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY","")
try:
    from openai import OpenAI
    _openai = OpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None
except Exception:
    _openai = None

# Biometrics
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature

# Notifications ENV
DRY_RUN = os.environ.get("DRY_RUN","true").lower()=="true"
SMTP_HOST = os.environ.get("SMTP_HOST")
SMTP_PORT = int(os.environ.get("SMTP_PORT","587"))
SMTP_USER = os.environ.get("SMTP_USER")
SMTP_PASS = os.environ.get("SMTP_PASS")
TWILIO_SID = os.environ.get("TWILIO_SID")
TWILIO_TOKEN = os.environ.get("TWILIO_TOKEN")
TWILIO_FROM = os.environ.get("TWILIO_FROM")
FCM_SERVER_KEY = os.environ.get("FCM_SERVER_KEY")

app = FastAPI(title="Pocket Doctor V2.8 — FULL Suite", version="2.8.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

BASE_DIR = os.path.dirname(__file__)
STATIC_DIR = os.path.join(BASE_DIR, "static")
UPLOADS_DIR = os.path.join(STATIC_DIR, "uploads")
DATA_DIR = os.path.join(BASE_DIR, "data")
STORAGE_DIR = os.path.join(BASE_DIR, "storage")
USERS_FILE = os.path.join(BASE_DIR, "users.json")
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
os.makedirs(UPLOADS_DIR, exist_ok=True)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="v1/auth/login")
JWT_SECRET = os.environ.get("JWT_SECRET", "demo-secret-please-override").encode()

def _b64(b: bytes) -> str: return base64.urlsafe_b64encode(b).decode().rstrip("=")
def _jwt_sign(payload: dict) -> str:
    header = _b64(json.dumps({"alg":"HS256","typ":"JWT"}).encode())
    body = _b64(json.dumps(payload).encode())
    sig = _b64(hmac.new(JWT_SECRET, f"{header}.{body}".encode(), digestmod="sha256").digest())
    return f"{header}.{body}.{sig}"
def _jwt_verify(token: str) -> dict:
    try:
        header, body, sig = token.split(".")
        expected = _b64(hmac.new(JWT_SECRET, f"{header}.{body}".encode(), digestmod="sha256").digest())
        if not hmac.compare_digest(sig, expected): raise ValueError("sig")
        payload = json.loads(base64.urlsafe_b64decode(body + "==").decode())
        if payload.get("exp") and payload["exp"] < int(time.time()): raise ValueError("exp")
        return payload
    except Exception:
        raise HTTPException(401, "Invalid token")
def _load_users(): return json.load(open(USERS_FILE,"r",encoding="utf-8"))

class LoginBody(BaseModel): email: str; password: str
@app.post("/v1/auth/login")
def login(body: LoginBody):
    u = next((x for x in _load_users()["users"] if x["email"].lower()==body.email.lower()), None)
    if not u or hashlib.sha256((u["salt"]+body.password).encode()).hexdigest()!=u["password_hash"]:
        raise HTTPException(401, "Invalid credentials")
    now = int(time.time())
    token = _jwt_sign({"sub": u["id"], "email": u["email"], "iat": now, "exp": now + 3600*12})
    return {"access_token": token, "token_type":"bearer"}
def get_user(token: str = Depends(oauth2_scheme), request: Request = None):
    payload = _jwt_verify(token); uid = payload.get("sub")
    u = next((x for x in _load_users()["users"] if x["id"]==uid), None)
    if not u: raise HTTPException(401, "User not found")
    request.state.user_id = uid; return u

@app.get("/healthz")
def healthz(): return {"ok": True, "service": "pocket-doctor", "version": "2.8.0"}

# --- Biometrics ---
def _bio_box(uid: str):
    p = os.path.join(STORAGE_DIR, uid, "biometrics.json")
    return json.load(open(p,"r",encoding="utf-8")) if os.path.isfile(p) else {"devices":[], "elevations":{}}
def _bio_save(uid: str, box: dict):
    p = os.path.join(STORAGE_DIR, uid, "biometrics.json")
    os.makedirs(os.path.join(STORAGE_DIR, uid), exist_ok=True)
    json.dump(box, open(p,"w",encoding="utf-8"), ensure_ascii=False, indent=2)
class BioRegBody(BaseModel): deviceLabel: str; publicKey: str
@app.post("/v2/auth/biometric/register")
def bio_register(body: BioRegBody, user: dict = Depends(get_user)):
    uid = user["id"]; box = _bio_box(uid)
    Ed25519PublicKey.from_public_bytes(base64.urlsafe_b64decode(body.publicKey + "=="))
    did = "bio_"+uuid.uuid4().hex[:8]
    box["devices"].append({"id":did,"label":body.deviceLabel,"publicKey":body.publicKey,"created":int(time.time())})
    _bio_save(uid, box); return {"id": did}
@app.get("/v2/auth/biometric/challenge")
def bio_challenge(user: dict = Depends(get_user)): return {"challenge": _b64(os.urandom(32))}
class BioVerifyBody(BaseModel): deviceId: str; challenge: str; signature: str
@app.post("/v2/auth/biometric/verify")
def bio_verify(body: BioVerifyBody, user: dict = Depends(get_user)):
    uid = user["id"]; box = _bio_box(uid)
    dev = next((d for d in box["devices"] if d["id"]==body.deviceId), None)
    if not dev: raise HTTPException(404,"Device not found")
    pk = Ed25519PublicKey.from_public_bytes(base64.urlsafe_b64decode(dev["publicKey"] + "=="))
    try:
        pk.verify(base64.urlsafe_b64decode(body.signature + "=="), base64.urlsafe_b64decode(body.challenge + "=="))
    except InvalidSignature:
        raise HTTPException(401,"Signature invalid")
    elev_id = hashlib.sha256(f"{uid}:{body.deviceId}:{body.challenge}".encode()).hexdigest()[:16]
    box["elevations"][elev_id] = int(time.time()) + 600
    _bio_save(uid, box)
    return {"elevated": True, "elevationId": elev_id, "expires": box["elevations"][elev_id]}

# --- File upload ---
@app.post("/v2/upload")
async def upload_any(kind: str = Form(...), file: UploadFile = File(...), user: dict = Depends(get_user)):
    uid = user["id"]
    ext = os.path.splitext(file.filename)[1].lower()
    fid = f"{kind}_{uuid.uuid4().hex[:8]}{ext or ''}"
    user_dir = os.path.join(UPLOADS_DIR, uid); os.makedirs(user_dir, exist_ok=True)
    fp = os.path.join(user_dir, fid)
    with open(fp, "wb") as out: out.write(await file.read())
    return {"fileId": fid, "kind": kind, "url": f"/files/uploads/{uid}/{fid}"}
@app.get("/files/uploads/{uid}/{name}")
def get_upload(uid: str, name: str, user: dict = Depends(get_user)):
    if user["id"] != uid: raise HTTPException(403, "Forbidden")
    fp = os.path.join(UPLOADS_DIR, uid, name)
    if not os.path.isfile(fp): return PlainTextResponse("Not found", status_code=404)
    return FileResponse(fp)

# --- Ingestion (wearables) ---
class Event(BaseModel): type: str; value: float; unit: str; ts: int; source: str | None = None
def _ts_path(uid: str, source: str):
    p = os.path.join(STORAGE_DIR, uid, "timeseries"); os.makedirs(p, exist_ok=True)
    return os.path.join(p, f"{source}.jsonl")
def _append_events(uid: str, source: str, events: list[dict]):
    path = _ts_path(uid, source); dedup=set()
    if os.path.isfile(path):
        for ln in open(path,"r",encoding="utf-8"):
            try:
                obj = json.loads(ln); dedup.add((obj.get("type"), obj.get("ts"), obj.get("source")))
            except: pass
    added=0; skipped=0
    with open(path,"a",encoding="utf-8") as f:
        for e in events:
            key=(e.get("type"), e.get("ts"), e.get("source"))
            if key in dedup: skipped+=1; continue
            f.write(json.dumps(e, ensure_ascii=False)+"\n"); added+=1
    return added, skipped
@app.post("/v2/import/{provider}")
def import_provider(provider: str, events: list[Event], user: dict = Depends(get_user)):
    provider = provider.lower()
    if provider not in {"applehealth","googlefit","garmin","aura","oura"}:
        raise HTTPException(400,"Unsupported provider")
    src = {"applehealth":"Apple Health","googlefit":"Google Fit","garmin":"Garmin","aura":"AURA","oura":"OURA"}[provider]
    evs = [e.dict() for e in events]
    for e in evs: e["source"]=src
    added, skipped = _append_events(user["id"], src, evs)
    return {"accepted": added, "deduped": skipped}

# --- PDF labs & DICOM metadata ---
def _extract_pdf_text(fp: str) -> str:
    if not _pdf_ok: return ""
    try:
        reader = PdfReader(fp); out=""
        for p in reader.pages: out += p.extract_text() or ""
        return out
    except Exception:
        return ""
def _parse_basic_labs(text: str):
    items=[]; pats=[
        ("LDL", r"LDL[^0-9]*([0-9]+(?:\.[0-9]+)?)\s*(mg/dL|mmol/L)"),
        ("HbA1c", r"HbA1c[^0-9]*([0-9]+(?:\.[0-9]+)?)\s*%"),
        ("Glucose", r"Glucose[^0-9]*([0-9]+(?:\.[0-9]+)?)\s*(mg/dL|mmol/L)"),
        ("Hemoglobin", r"Hemoglobin[^0-9]*([0-9]+(?:\.[0-9]+)?)\s*(g/L|g/dL)"),
        ("TSH", r"TSH[^0-9]*([0-9]+(?:\.[0-9]+)?)\s*(mIU/L|uIU/mL)"),
        ("CRP", r"CRP[^0-9]*([0-9]+(?:\.[0-9]+)?)\s*(mg/L)"),
    ]
    for name, pat in pats:
        m = re.search(pat, text, flags=re.IGNORECASE)
        if m:
            val = float(m.group(1)); unit = m.group(2) if len(m.groups())>1 else ( "%" if name=="HbA1c" else "" )
            items.append({"analyte":name,"value":val,"unit":unit,"originalText":m.group(0)})
    return items
@app.post("/v2/import/labs/pdf")
async def import_labs_pdf(file: UploadFile = File(...), labName: str = Form("Unknown Lab"), user: dict = Depends(get_user)):
    uid = user["id"]; user_dir = os.path.join(UPLOADS_DIR, uid); os.makedirs(user_dir, exist_ok=True)
    fp = os.path.join(user_dir, f"labs_{uuid.uuid4().hex[:8]}.pdf")
    with open(fp,"wb") as out: out.write(await file.read())
    text = _extract_pdf_text(fp); parsed = _parse_basic_labs(text) if text else []
    return {"parsed": parsed, "textLength": len(text), "lab": labName, "pdfStored": True}

@app.post("/v2/import/dicom/metadata")
async def import_dicom_metadata(file: UploadFile = File(...), user: dict = Depends(get_user)):
    if not _dicom_ok: raise HTTPException(501,"pydicom not available in this build")
    uid = user["id"]; user_dir = os.path.join(UPLOADS_DIR, uid); os.makedirs(user_dir, exist_ok=True)
    fp = os.path.join(user_dir, f"dicom_{uuid.uuid4().hex[:8]}.dcm")
    with open(fp,"wb") as out: out.write(await file.read())
    ds = pydicom.dcmread(fp, stop_before_pixels=True, force=True)
    info = {k: str(getattr(ds, k, "")) for k in ["StudyDate","Modality","BodyPartExamined","PatientAge","SeriesDescription"]}
    return {"metadata": info}

# --- Normalization (UCUM-lite + LOINC-lite) ---
def _loinc_map():
    return json.load(open(os.path.join(DATA_DIR,"loinc_map.json"),"r",encoding="utf-8"))
def _normalize_unit(name: str, value: float, unit: str):
    n=name.lower(); u=unit
    try:
        if n in ["ldl","hdl","cholesterol","triglycerides"]:
            if u.lower()=="mg/dl":
                return (value/88.57,"mmol/L") if n=="triglycerides" else (value/38.67,"mmol/L")
            if u.lower()=="mmol/l":
                return (value*88.57,"mg/dL") if n=="triglycerides" else (value*38.67,"mg/dL")
        if n=="glucose":
            if u.lower()=="mg/dl": return value/18.0, "mmol/L"
            if u.lower()=="mmol/l": return value*18.0, "mg/dL"
        if n=="hemoglobin":
            if u.lower()=="g/l": return value/10.0, "g/dL"
            if u.lower()=="g/dl": return value*10.0, "g/L"
    except Exception: pass
    return value, unit
class LabItem(BaseModel):
    analyte: str; value: float; unit: str
    ref_low: float | None = None; ref_high: float | None = None; lab_name: str | None = None
@app.post("/v2/norm/labs")
def norm_labs(items: list[LabItem], user: dict = Depends(get_user)):
    mp=_loinc_map(); out=[]
    for it in items:
        name=it.analyte.strip(); loinc=None; canonical=name
        for k,v in mp.items():
            if name.lower()==k.lower() or any(name.lower()==a.lower() for a in v["aliases"]):
                loinc=v["loinc"]; canonical=k; break
        nv, nu = _normalize_unit(name, it.value, it.unit)
        out.append({"name": name, "canonical": canonical, "loinc": loinc,
                    "original": {"value": it.value, "unit": it.unit, "ref_low": it.ref_low, "ref_high": it.ref_high, "lab_name": it.lab_name},
                    "normalized": {"value": round(nv,3), "unit": nu}})
    return {"mapped": out}

# --- Agent: interpret bundle ---
def _agent_fallback(content: str):
    flags=[]; 
    if "LDL" in content and ("148" in content or "160" in content): flags.append("Можливе підвищення LDL")
    if "HbA1c" in content and ("6.2" in content or "6.5" in content): flags.append("Підвищений HbA1c")
    if "QTc 460" in content: flags.append("Подовжений QTc")
    recs=["Перевірте з лікарем.","Слідкуйте за факторами ризику."]
    plan=["Прогулянка 30–40 хв","Сьогодні 7–8 год сну","Повторити тести у рекомендовані строки"]
    return {"summary":"Сукупний аналіз файлів виконано.","flags":flags,"recommendations":recs,"plan":plan,"urgency":"звичайна","disclaimer":"Це не медична порада.","structured":{}}
class BundleItem(BaseModel): kind: str; fileId: str
class BundleBody(BaseModel): files: list[BundleItem]; context: dict | None = None
def _read_file(uid: str, fid: str) -> str:
    fp = os.path.join(UPLOADS_DIR, uid, fid)
    if not os.path.isfile(fp): return ""
    try: return open(fp,"r",encoding="utf-8",errors="ignore").read()
    except Exception: return ""
@app.post("/v2/ai/agent/interpret-bundle")
def interpret_bundle(body: BundleBody, elevationid: str | None = Header(default=None, alias="ElevationId"), user: dict = Depends(get_user)):
    uid = user["id"]
    texts=["== {}/{} ==\n{}".format(f.kind, f.fileId, _read_file(uid, f.fileId)) for f in body.files]
    content="\n\n".join(texts)
    if not content: raise HTTPException(400,"No files content")
    if _openai:
        sys = open(os.path.join(TEMPLATES_DIR,"system.txt")).read()
        usr = open(os.path.join(TEMPLATES_DIR,"user.txt")).read().format(context=json.dumps(body.context or {}, ensure_ascii=False), data=content)
        try:
            resp = _openai.chat.completions.create(model=OPENAI_MODEL, temperature=float(os.environ.get("AGENT_TEMPERATURE","0.1")), response_format={"type":"json_object"}, messages=[{"role":"system","content":sys},{"role":"user","content":usr}])
            out = json.loads(resp.choices[0].message.content); out.setdefault("disclaimer","Це не медична порада.")
        except Exception: out = _agent_fallback(content)
    else: out=_agent_fallback(content)
    box_path = os.path.join(STORAGE_DIR, user["id"], "interpretations.json"); box = json.load(open(box_path,"r",encoding="utf-8")) if os.path.isfile(box_path) else {"items":[]}
    ev={"id":"ev_"+uuid.uuid4().hex[:8],"kind":"bundle","ts":int(time.time()),"usedLLM": bool(_openai), "result": out}
    box["items"].append(ev); os.makedirs(os.path.join(STORAGE_DIR, user["id"]), exist_ok=True); json.dump(box, open(box_path,"w",encoding="utf-8"), ensure_ascii=False, indent=2)
    return {"event": ev}

# --- Recalls iCal ---
def _recalls(uid: str):
    p = os.path.join(STORAGE_DIR, uid, "recalls.json")
    return json.load(open(p,"r",encoding="utf-8")) if os.path.isfile(p) else {"items":[],"config":{}}
@app.get("/v2/recalls/ical")
def recalls_ical(user: dict = Depends(get_user)):
    uid = user["id"]; box = _recalls(uid)
    lines=["BEGIN:VCALENDAR","VERSION:2.0","PRODID:-//PocketDoctor//V2.8//EN"]
    for it in box.get("items",[]):
        if it.get("status")!="scheduled": continue
        dt = datetime.datetime.utcfromtimestamp(it["due"]).strftime("%Y%m%dT%H%M%SZ")
        uidv = f"{it['id']}@pocket-doctor"
        lines += ["BEGIN:VEVENT", f"UID:{uidv}", f"DTSTAMP:{dt}", f"DTSTART:{dt}", f"SUMMARY:{it.get('title')} (Pocket Doctor)", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    ics="\r\n".join(lines)
    return Response(content=ics, media_type="text/calendar")

# --- Timeline & Trends & Insights ---
@app.get("/v2/timeline/events")
def timeline_events(frm: int = Query(None), to: int = Query(None), user: dict = Depends(get_user)):
    uid = user["id"]; items=[]
    ts_dir = os.path.join(STORAGE_DIR, uid, "timeseries")
    if os.path.isdir(ts_dir):
        for fn in os.listdir(ts_dir):
            for ln in open(os.path.join(ts_dir, fn),"r",encoding="utf-8"):
                try:
                    e=json.loads(ln); t=e.get("ts",0)
                    if frm and t<frm: continue
                    if to and t>to: continue
                    items.append({"kind":"timeseries","data":e})
                except: pass
    ip_path = os.path.join(STORAGE_DIR, uid, "interpretations.json")
    if os.path.isfile(ip_path):
        box=json.load(open(ip_path,"r",encoding="utf-8"))
        for it in box.get("items",[]): items.append({"kind":"interpretation","data":it})
    items.sort(key=lambda x: x["data"].get("ts",0))
    return {"items": items}

@app.get("/v2/timeline/trend")
def timeline_trend(metric: str = "LDL", window_days: int = 180, user: dict = Depends(get_user)):
    uid = user["id"]
    now = int(time.time()); frm = now - window_days*86400
    vals=[]
    ip_path = os.path.join(STORAGE_DIR, uid, "interpretations.json")
    if os.path.isfile(ip_path):
        box=json.load(open(ip_path,"r",encoding="utf-8"))
        for it in box.get("items",[]):
            if it["ts"]<frm: continue
            st = it.get("result",{}).get("structured",{})
            v = st.get(metric) or st.get(metric.lower()) or None
            if isinstance(v,(int,float)): vals.append((it["ts"], float(v)))
    vals.sort()
    if not vals: return {"metric": metric, "count": 0, "delta": None, "avg": None}
    first, last = vals[0][1], vals[-1][1]
    delta = last - first
    avg = sum(v for _,v in vals)/len(vals)
    return {"metric": metric, "count": len(vals), "delta": round(delta,3), "avg": round(avg,3)}

@app.get("/v2/timeline/insights/today")
def insights_today(user: dict = Depends(get_user)):
    uid = user["id"]
    now=int(time.time()); dayago=now-86400
    ts_dir = os.path.join(STORAGE_DIR, uid, "timeseries")
    steps=0; hr_vals=[]
    if os.path.isdir(ts_dir):
        for fn in os.listdir(ts_dir):
            for ln in open(os.path.join(ts_dir, fn),"r",encoding="utf-8"):
                try:
                    e=json.loads(ln); t=e.get("ts",0)
                    if t<dayago: continue
                    if e.get("type")=="steps": steps += int(e.get("value",0))
                    if e.get("type")=="heart_rate": hr_vals.append(float(e.get("value",0)))
                except: pass
    hr_avg = round(sum(hr_vals)/len(hr_vals),1) if hr_vals else None
    cards=[{"title":"Кроки за 24г","value":steps},{"title":"Пульс, середній за 24г","value":hr_avg}]
    return {"cards": cards}

# --- Daily (overview/goals/required-labs) ---
def _goals_path(uid: str): return os.path.join(STORAGE_DIR, uid, "daily_goals.json")
def _goals(uid: str):
    p=_goals_path(uid)
    if os.path.isfile(p): return json.load(open(p,"r",encoding="utf-8"))
    g={"steps_per_day":8000,"sleep_hours":7.5,"water_l":2.0,"stand_minutes":30}
    json.dump(g, open(p,"w",encoding="utf-8"), ensure_ascii=False, indent=2); return g
@app.get("/v2/daily/goals")
def daily_goals(user: dict = Depends(get_user)): return _goals(user["id"])
class GoalsBody(BaseModel):
    steps_per_day: int | None = None; sleep_hours: float | None = None; water_l: float | None = None; stand_minutes: int | None = None
@app.put("/v2/daily/goals")
def daily_goals_put(body: GoalsBody, user: dict = Depends(get_user)):
    g=_goals(user["id"]); data=body.dict(exclude_unset=True)
    g.update(data); json.dump(g, open(_goals_path(user["id"]),"w",encoding="utf-8"), ensure_ascii=False, indent=2); return g
def _midnight_range(date_str: str):
    d = datetime.datetime.strptime(date_str, "%Y-%m-%d")
    start = int(d.replace(tzinfo=datetime.timezone.utc).timestamp()); end = start + 86400 - 1; return start, end
def _sleep_window(date_str: str):
    d = datetime.datetime.strptime(date_str, "%Y-%m-%d")
    start = int((d - datetime.timedelta(days=1)).replace(hour=18, minute=0, second=0, tzinfo=datetime.timezone.utc).timestamp())
    end = int(d.replace(hour=12, minute=0, second=0, tzinfo=datetime.timezone.utc).timestamp()); return start, end
def _all_events(uid: str):
    ts_dir = os.path.join(STORAGE_DIR, uid, "timeseries"); items=[]
    if os.path.isdir(ts_dir):
        for fn in os.listdir(ts_dir):
            for ln in open(os.path.join(ts_dir, fn),"r",encoding="utf-8"):
                try: items.append(json.loads(ln))
                except: pass
    return items
def _events_between(uid: str, typ: str, start: int, end: int):
    return [float(e["value"]) for e in _all_events(uid) if e.get("type")==typ and start<=int(e.get("ts",0))<=end]
@app.get("/v2/daily/required-labs")
def daily_required_labs(user: dict = Depends(get_user)):
    rules = json.load(open(os.path.join(DATA_DIR,"required_labs.json"),"r",encoding="utf-8"))
    rec = _recalls(user["id"]); soon = int(time.time()) + 90*86400
    dueSoon = [x for x in rec.get("items",[]) if x.get("status","scheduled")=="scheduled" and x.get("due",0)<=soon]
    return {"baseRules": rules["rules"], "dueSoon": dueSoon}
@app.get("/v2/daily/overview")
def daily_overview(date: str = Query(None, description="YYYY-MM-DD"), user: dict = Depends(get_user)):
    if not date: date = datetime.datetime.utcnow().strftime("%Y-%m-%d")
    uid=user["id"]; g=_goals(uid)
    day_start, day_end = _midnight_range(date); sleep_start, sleep_end = _sleep_window(date)
    steps = int(sum(_events_between(uid, "steps", day_start, day_end)))
    hrvs = _events_between(uid, "hrv", day_start-3600*12, day_end)
    spo2s = _events_between(uid, "spo2", day_start-3600*12, day_end)
    vo2s = _events_between(uid, "vo2max", day_start-7*86400, day_end)
    sleep_min = int(sum(_events_between(uid, "sleep", sleep_start, sleep_end)))
    def avg(x): return round(sum(x)/len(x),1) if x else None
    readiness = 50
    if sleep_min/60.0>=g["sleep_hours"]: readiness+=20
    if steps>=g["steps_per_day"]: readiness+=15
    if hrvs and avg(hrvs)>=50: readiness+=10
    if spo2s and avg(spo2s)>=95: readiness+=5
    readiness=min(100, readiness)
    actions=[]
    if steps<g["steps_per_day"]:
        actions.append({"type":"activity","title":"Кроки сьогодні","target":g["steps_per_day"],"current":steps,"tip":"3×10 хв прогулянки"})
    if (sleep_min/60.0)<g["sleep_hours"]:
        actions.append({"type":"sleep","title":"Сон цієї ночі","target_hours":g["sleep_hours"],"lastNight_hours":round(sleep_min/60.0,1),"tip":"Лягай до 23:00"})
    rec = _recalls(uid); now=int(time.time()); soon = now + 30*86400
    dueSoon = [x for x in rec.get("items",[]) if x.get("status","scheduled")=="scheduled" and now <= x.get("due",0) <= soon]
    for r in dueSoon:
        actions.append({"type":"screening","title":r.get("title","Дослідження"),"due":r["due"],"tip":"Заплануй у найближчі дні."})
    return {"date": date, "cards": {"sleep_hours": round(sleep_min/60.0,2), "steps": steps, "hrv_ms_avg": avg(hrvs), "spo2_avg": avg(spo2s), "vo2max_mlkgmin": avg(vo2s)}, "readiness": readiness, "todayActions": actions}

# --- Metrics summary ---
def _stats(vals: list[float]):
    if not vals: return None
    return {"avg": round(statistics.mean(vals),2), "min": round(min(vals),2), "max": round(max(vals),2)}
@app.get("/v2/metrics/summary")
def metrics_summary(window_days: int = 30, user: dict = Depends(get_user)):
    uid=user["id"]; evs=_all_events(uid)
    now=int(time.time()); start=now-window_days*86400; filt=[e for e in evs if int(e.get("ts",0))>=start]
    def pick(t): return [float(e["value"]) for e in filt if e.get("type")==t]
    out={"hrv": _stats(pick("hrv")),"spo2": _stats(pick("spo2")),"vo2max": _stats(pick("vo2max")),"steps": _stats(pick("steps")),"heart_rate": _stats(pick("heart_rate")),"sleep_min": _stats(pick("sleep"))}
    labels={}
    if out["spo2"]: labels["spo2"] = "норма" if out["spo2"]["avg"]>=95 else "низько"
    if out["hrv"]: labels["hrv"] = "краще" if out["hrv"]["avg"]>=50 else "нижче середнього"
    if out["vo2max"]: labels["vo2max"] = "добре" if out["vo2max"]["avg"]>=40 else "потребує уваги"
    out["labels"]=labels; return out

# --- Weekly plans ---
def _monday(date=None):
    d = datetime.date.fromtimestamp(date) if date else datetime.date.today()
    monday = d - datetime.timedelta(days=d.weekday())
    return monday
def _plan_path(uid: str, monday: datetime.date):
    p = os.path.join(STORAGE_DIR, uid, "plans"); os.makedirs(p, exist_ok=True)
    return os.path.join(p, f"week_{monday.isoformat()}.json")
class PlanPrefs(BaseModel):
    target_steps: int | None = None; days_strength: int | None = 2; days_cardio: int | None = 3; long_walk_min: int | None = 45
@app.post("/v2/plans/weekly/generate")
def plan_generate(prefs: PlanPrefs | None = None, user: dict = Depends(get_user)):
    uid=user["id"]; monday=_monday()
    target = prefs.target_steps if prefs and prefs.target_steps else 9000; long_walk = prefs.long_walk_min if prefs and prefs.long_walk_min is not None else 45
    plan={"week_start": monday.isoformat(), "target_steps": target, "days": []}
    days=["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]
    templates={"Mon":{"walk_min":30,"strength":True},"Tue":{"walk_min":long_walk,"cardio":True},"Wed":{"walk_min":30},"Thu":{"walk_min":35,"cardio":True},"Fri":{"walk_min":30,"strength":True},"Sat":{"walk_min":45,"cardio":True},"Sun":{"walk_min":20,"rest":True}}
    for i,dn in enumerate(days):
        day=(monday + datetime.timedelta(days=i)).isoformat(); t=templates[dn].copy(); t["date"]=day; t["notes"]="Легка активність" if t.get("rest") else "Фокус на техніці" if t.get("strength") else "Аеробна зона 2"; plan["days"].append(t)
    path=_plan_path(uid, monday); json.dump(plan, open(path,"w",encoding="utf-8"), ensure_ascii=False, indent=2); return plan
@app.get("/v2/plans/weekly/current")
def plan_current(user: dict = Depends(get_user)):
    uid=user["id"]; monday=_monday(); path=_plan_path(uid, monday)
    if not os.path.isfile(path): return plan_generate(user=user)
    return json.load(open(path,"r",encoding="utf-8"))
class CompleteBody(BaseModel): date: str; kind: str
@app.post("/v2/plans/weekly/complete")
def plan_complete(body: CompleteBody, user: dict = Depends(get_user)):
    uid=user["id"]; monday=_monday(); path=_plan_path(uid, monday)
    if not os.path.isfile(path): raise HTTPException(404,"Plan not found")
    plan=json.load(open(path,"r",encoding="utf-8"))
    for d in plan["days"]:
        if d["date"]==body.date:
            done = d.setdefault("done",[])
            if body.kind not in done: done.append(body.kind)
            json.dump(plan, open(path,"w",encoding="utf-8"), ensure_ascii=False, indent=2); return {"ok":True,"day":d}
    raise HTTPException(404,"Date not in plan")

# --- Notifications (push/email/SMS) ---
def _notify_box(uid: str):
    p=os.path.join(STORAGE_DIR, uid, "notify.json")
    return json.load(open(p,"r",encoding="utf-8")) if os.path.isfile(p) else {"push":[], "email":None, "phone":None, "log":[]}
def _notify_save(uid: str, box: dict):
    p=os.path.join(STORAGE_DIR, uid, "notify.json"); os.makedirs(os.path.join(STORAGE_DIR, uid), exist_ok=True)
    json.dump(box, open(p,"w",encoding="utf-8"), ensure_ascii=False, indent=2)
class PushRegister(BaseModel): fcmToken: str | None = None; apnsToken: str | None = None
@app.post("/v2/notify/push/register")
def notif_push_register(body: PushRegister, user: dict = Depends(get_user)):
    uid=user["id"]; box=_notify_box(uid)
    if body.fcmToken: box["push"].append({"kind":"fcm","token":body.fcmToken,"ts":int(time.time())})
    if body.apnsToken: box["push"].append({"kind":"apns","token":body.apnsToken,"ts":int(time.time())})
    _notify_save(uid, box); return {"registered": len(box["push"])}
class EmailRegister(BaseModel): email: str
@app.post("/v2/notify/email/register")
def notif_email_register(body: EmailRegister, user: dict = Depends(get_user)):
    uid=user["id"]; box=_notify_box(uid); box["email"]=body.email; _notify_save(uid, box); return {"ok":True}
class SmsRegister(BaseModel): phone: str
@app.post("/v2/notify/sms/register")
def notif_sms_register(body: SmsRegister, user: dict = Depends(get_user)):
    uid=user["id"]; box=_notify_box(uid); box["phone"]=body.phone; _notify_save(uid, box); return {"ok":True}
class NotifBody(BaseModel): title: str; message: str
@app.post("/v2/notify/test")
def notif_test(body: NotifBody, user: dict = Depends(get_user)):
    uid=user["id"]; box=_notify_box(uid)
    entry={"ts":int(time.time()), "title": body.title, "message": body.message, "channels": []}
    for p in box.get("push", []):
        if p["kind"]=="fcm" and FCM_SERVER_KEY and not DRY_RUN and _requests_ok:
            try:
                hdr = {"Authorization": f"key={FCM_SERVER_KEY}", "Content-Type":"application/json"}
                payload = {"to": p["token"], "notification":{"title": body.title, "body": body.message}}
                _requests.post("https://fcm.googleapis.com/fcm/send", json=payload, headers=hdr, timeout=5)
                entry["channels"].append("push:fcm")
            except Exception:
                entry["channels"].append("push:fcm(error)")
        else:
            entry["channels"].append(f"push:{p['kind']}")
    if box.get("email"):
        entry["channels"].append("email")
    if box.get("phone"):
        entry["channels"].append("sms")
    box["log"].append(entry); _notify_save(uid, box)
    return {"ok": True, "dryRun": DRY_RUN, "entry": entry}
@app.get("/v2/notify/log")
def notif_log(user: dict = Depends(get_user)): return _notify_box(user["id"]).get("log",[])

# --- System caps ---
@app.get("/v2/system/capabilities")
def system_caps(user: dict = Depends(get_user)):
    return {"llmConfigured": bool(_openai), "pdf": _pdf_ok, "dicom": _dicom_ok, "requests": _requests_ok}

# ====== NEUROBRAIN ADD-ONS (V2.8) ======

# ---- Digital Twin: what-if simulation ----
class TwinScenario(BaseModel):
    weeks: int = 8
    plus_walk_min_per_day: int = 30
    weight_change_percent: float = 0.0
    meditation_days_per_week: int = 3
    sleep_schedule_shift_min: int = -30
class TwinOutput(BaseModel):
    weeks: int; projections: dict; notes: list[str]; disclaimer: str
@app.post("/v2/twin/simulate", response_model=TwinOutput)
def twin_simulate(body: TwinScenario, user: dict = Depends(get_user)):
    uid=user["id"]; evs=_all_events(uid); last14=[e for e in evs if int(e.get("ts",0))>=int(time.time())-14*86400]
    def pick(t): return [float(e["value"]) for e in last14 if e.get("type")==t]
    hrv, vo2, sleep, steps, hr = pick("hrv"), pick("vo2max"), pick("sleep"), pick("steps"), pick("heart_rate")
    def avg(x, dflt): return (sum(x)/len(x)) if x else dflt
    base = {"hrv": avg(hrv, 45.0), "vo2": avg(vo2, 38.0), "sleep_h": avg(sleep, 420)/60.0, "steps": avg(steps, 6000.0), "rest_hr": avg(hr, 62.0)}
    w = max(4, min(12, body.weeks))
    walk_gain_hrv = 0.06 * body.plus_walk_min_per_day * (w/8)
    walk_gain_vo2 = 0.03 * body.plus_walk_min_per_day * (w/8)
    weight_gain_vo2 = -0.2 * body.weight_change_percent * (w/8)
    med_hrv = 0.8 * body.meditation_days_per_week * (w/8)
    sleep_hrv = 0.5 * (max(0, -body.sleep_schedule_shift_min)/30)
    proj = {
        "hrv_ms": round(base["hrv"] + walk_gain_hrv + med_hrv + sleep_hrv, 1),
        "vo2max": round(base["vo2"] + walk_gain_vo2 + weight_gain_vo2, 1),
        "sleep_hours": round(base["sleep_h"] + max(0, -body.sleep_schedule_shift_min)/60 * 0.2, 2),
        "resting_hr": round(max(48.0, base["rest_hr"] - (walk_gain_vo2*0.6 + med_hrv*0.05)), 1)
    }
    ci = {"hrv_ms":[round(proj["hrv_ms"]*0.92,1), round(proj["hrv_ms"]*1.08,1)],
          "vo2max":[round(proj["vo2max"]*0.95,1), round(proj["vo2max"]*1.05,1)],
          "sleep_hours":[round(proj["sleep_hours"]*0.9,2), round(proj["sleep_hours"]*1.1,2)],
          "resting_hr":[round(proj["resting_hr"]*0.95,1), round(proj["resting_hr"]*1.05,1)]}
    return {"weeks": w, "projections": {"point": proj, "ci50": ci},
            "notes": ["Модель спрощена, параметри евристичні.", "Результат не є діагнозом."],
            "disclaimer":"Це не медична порада та не діагноз."}

# ---- Longevity score ----
class LongevityInput(BaseModel):
    labs: dict = {}
    metrics: dict = {}
@app.post("/v2/longevity/score")
def longevity_score(body: LongevityInput, user: dict = Depends(get_user)):
    def _age(bd: str):
        try: y,m,d=map(int,bd.split("-")); dob=datetime.date(y,m,d); return (datetime.date.today()-dob).days/365.25
        except: return 40.0
    age = _age(get_user.__self__._load_users()["users"][0].get("profile",{}).get("birthDate","1990-01-01")) if hasattr(get_user,'__self__') else 40.0
    LDL = body.labs.get("LDL",{}).get("value", 130.0); HDL = body.labs.get("HDL",{}).get("value", 45.0)
    A1c = body.labs.get("HbA1c",{}).get("value", 5.6); CRP = body.labs.get("CRP",{}).get("value", 1.0)
    HRV = body.metrics.get("hrv", 45.0); VO2 = body.metrics.get("vo2max", 38.0); SLP = body.metrics.get("sleep_h", 7.0)
    score = 0.0
    score += (LDL-100)/50 * 2.0; score += (55-HDL)/15 * 1.5; score += (A1c-5.2)/0.8 * 2.0
    score += (CRP-1.0)/2.0 * 1.2; score += (50-HRV)/15 * 1.0; score += (45-VO2)/10 * 2.0; score += (7.5-SLP)/1.5 * 0.8
    bio_age = round(age + score, 1)
    factors = sorted([("LDL",(LDL-100)/50*2.0),("HDL",(55-HDL)/15*1.5),("HbA1c",(A1c-5.2)/0.8*2.0),("CRP",(CRP-1.0)/2.0*1.2),("HRV",(50-HRV)/15*1.0),("VO2max",(45-VO2)/10*2.0),("Sleep",(7.5-SLP)/1.5*0.8)], key=lambda x:-abs(x[1]))
    return {"age_chrono": round(age,1), "age_bio": bio_age, "delta": round(bio_age-age,1),
            "top_factors": [{"name":k, "impact": round(v,2)} for k,v in factors[:5]],
            "range": [round(bio_age-1.0,1), round(bio_age+1.0,1)],
            "disclaimer":"Оцінка наближена, не є медичною порадою або діагнозом."}

# ---- Risk Radar ----
@app.get("/v2/risk/radar")
def risk_radar(window_days: int = 14, user: dict = Depends(get_user)):
    evs = [e for e in _all_events(user["id"]) if int(e.get("ts",0))>=int(time.time())-window_days*86400]
    steps=[e for e in evs if e.get("type")=="steps"]; hr=[e for e in evs if e.get("type")=="heart_rate"]
    sleep=[e for e in evs if e.get("type")=="sleep"]; hrv=[e for e in evs if e.get("type")=="hrv"]
    def avg(lst): return sum(lst)/len(lst) if lst else None
    def val(lst): return [float(x["value"]) for x in lst]
    hr7, hr3 = avg(val(hr[-7:])), avg(val(hr[-3:])); hrv7, hrv3 = avg(val(hrv[-7:])), avg(val(hrv[-3:])); sl7, sl3 = avg(val(sleep[-7:])), avg(val(sleep[-3:]))
    sig=[]
    if hr3 and hr7 and (hr3-hr7)>5: sig.append({"name":"пульс спокою ↑","level":"середній","rationale":"+5 bpm до 7д","action":"зменши інтенсивність, відпочинок 24-48г"})
    if hrv3 and hrv7 and (hrv7-hrv3)>5: sig.append({"name":"HRV ↓","level":"середній","rationale":"падіння vs 7д","action":"сон +30-60 хв, легка прогулянка"})
    if sl3 and sl7 and (sl7-sl3)>45: sig.append({"name":"дефіцит сну","level":"високий","rationale":">45 хв менше","action":"ранній сон 2-3 ночі"})
    return {"window_days": window_days, "signals": sig, "disclaimer":"Це орієнтовні ранні сигнали, не діагноз."}

# ---- Nutrition ----
class NutritionInput(BaseModel): description: str
@app.post("/v3/nutrition/estimate")
def nutrition_estimate(body: NutritionInput, user: dict = Depends(get_user)):
    desc=body.description.lower()
    gi_hi = any(k in desc for k in ["білий рис","білий хліб","картопля фрі","сік","солодке","цукор","рис"])
    protein = any(k in desc for k in ["курка","риба","яйц","protein","тофу","йогурт"])
    fiber = any(k in desc for k in ["салат","овоч","квасол","цільнозер","горіх"])
    score = 0
    if gi_hi: score += 2
    if protein: score -= 1
    if fiber: score -= 1
    cat = "висока" if score>=2 else "середня" if score==1 else "низька"
    tips = []
    if gi_hi: tips.append("Додай білок/клітковину, зменш соки/солодке")
    if cat!="низька": tips.append("10-15 хв прогулянки після їжі")
    return {"glycemic_response": cat, "tips": tips, "disclaimer":"Оцінка приблизна; з CGM буде точніше."}
@app.post("/v3/nutrition/photo")
async def nutrition_photo(file: UploadFile = File(...), user: dict = Depends(get_user)):
    uid = user["id"]; user_dir = os.path.join(UPLOADS_DIR, uid); os.makedirs(user_dir, exist_ok=True)
    fp = os.path.join(user_dir, f"meal_{uuid.uuid4().hex[:8]}.jpg")
    with open(fp,"wb") as out: out.write(await file.read())
    return {"stored": True, "analysis":"unknown", "tip":"Додай опис страви через /v3/nutrition/estimate для прогнозу."}

# ---- Cardio Guardian ----
@app.get("/v3/cardio/guardian/check")
def cardio_guardian(user: dict = Depends(get_user)):
    evs=[e for e in _all_events(user["id"]) if int(e.get("ts",0))>=int(time.time())-7*86400]
    hr=[e for e in evs if e.get("type")=="heart_rate"]; steps=[e for e in evs if e.get("type")=="steps"]
    tachy=False
    for h in hr:
        if float(h["value"])>=120:
            near=[s for s in steps if abs(int(s["ts"])-int(h["ts"]))<=600]
            total_steps=sum(int(s["value"]) for s in near)
            if total_steps<100: tachy=True; break
    flags=[]
    if tachy: flags.append({"flag":"можлива тахікардія у спокої","action":"зафіксуй симптоми; обговори з лікарем"})
    return {"flags": flags, "disclaimer":"Скринінг-евристика; не діагноз."}

# ---- Respiratory audio (stub) ----
@app.post("/v3/resp/audio/screen")
async def resp_audio(file: UploadFile = File(...), user: dict = Depends(get_user)):
    uid = user["id"]; user_dir = os.path.join(UPLOADS_DIR, uid); os.makedirs(user_dir, exist_ok=True)
    fp = os.path.join(user_dir, f"resp_{uuid.uuid4().hex[:8]}.wav")
    with open(fp,"wb") as out: out.write(await file.read())
    return {"risk":"невідомо","note":"Локальний ML не ввімкнено у цій збірці. Це не діагноз."}

# ---- Medications ----
class MedsCheckInput(BaseModel): items: list[str]
@app.post("/v3/meds/check")
def meds_check(body: MedsCheckInput, user: dict = Depends(get_user)):
    db = json.load(open(os.path.join(DATA_DIR,"drug_interactions.json"),"r",encoding="utf-8"))
    lower=[x.strip().lower() for x in body.items]
    hits=[]
    for row in db:
        if row["a"] in lower and row["b"] in lower: hits.append(row)
        if row["b"] in lower and row["a"] in lower: hits.append(row)
    return {"interactions": hits, "disclaimer":"Не замінює консультацію з лікарем/фармацевтом."}
class MedReminder(BaseModel): name: str; times: list[str]
@app.post("/v3/meds/schedule")
def meds_schedule(body: MedReminder, user: dict = Depends(get_user)):
    uid=user["id"]; p=os.path.join(STORAGE_DIR, uid, "meds.json")
    box=json.load(open(p,"r",encoding="utf-8")) if os.path.isfile(p) else {"items":[]}
    it={"id":"med_"+uuid.uuid4().hex[:6],"name":body.name,"times":body.times,"created":int(time.time())}
    box["items"].append(it); os.makedirs(os.path.join(STORAGE_DIR, uid), exist_ok=True); json.dump(box, open(p,"w",encoding="utf-8"), ensure_ascii=False, indent=2)
    return it

# ---- Coach (MI) ----
class CoachTurn(BaseModel): message: str
@app.post("/v3/coach/chat")
def coach_chat(body: CoachTurn, user: dict = Depends(get_user)):
    return {"reply":"Що для тебе зараз було б найреалістичнішим маленьким кроком? Наприклад: 10 хв прогулянки після обіду або склянка води перед сном."}

# ---- Screening calendar ----
class ScreenConfig(BaseModel):
    avg_risk: bool = True
    program_available: bool = True
@app.post("/v3/screening/personalize")
def screening_personalize(cfg: ScreenConfig, user: dict = Depends(get_user)):
    uid=user["id"]
    rules = json.load(open(os.path.join(DATA_DIR,"recall_rules.json"),"r",encoding="utf-8")) if os.path.isfile(os.path.join(DATA_DIR,"recall_rules.json")) else {"items":[]}
    def _age_from_birthdate(birthDate: str) -> float:
        try:
            y,m,d = map(int, birthDate.split("-"))
            dob = datetime.date(y,m,d)
            today = datetime.date.today()
            return (today - dob).days / 365.25
        except Exception:
            return 40.0
    age = _age_from_birthdate(_load_users()["users"][0].get("profile",{}).get("birthDate","1990-01-01"))
    sex = (_load_users()["users"][0].get("profile",{}).get("sex","any") or "any").lower()
    due=[]; now=int(time.time())
    for r in rules.get("items",[]):
        if r["sex"]!="any" and r["sex"]!=sex: continue
        if age<r["age_min"] or age>r["age_max"]: continue
        cond = r.get("condition","always"); ok=True
        if "avg_risk" in cond and not cfg.avg_risk: ok=False
        if "program_available" in cond and not cfg.program_available: ok=False
        if not ok: continue
        due.append({"id": r["id"], "title": r["title"], "due": now + 30*86400, "status":"scheduled", "source": r["source"]})
    p=os.path.join(STORAGE_DIR, uid, "recalls.json")
    box=json.load(open(p,"r",encoding="utf-8")) if os.path.isfile(p) else {"items":[],"config":{}}
    box["items"] = due; box["config"] = cfg.dict()
    os.makedirs(os.path.join(STORAGE_DIR, uid), exist_ok=True); json.dump(box, open(p,"w",encoding="utf-8"), ensure_ascii=False, indent=2)
    return {"scheduled": due}
