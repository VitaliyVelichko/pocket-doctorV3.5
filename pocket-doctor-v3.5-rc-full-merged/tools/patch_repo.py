#!/usr/bin/env python3
import re, os

ROOT = os.path.abspath(os.getcwd())
API_APP = os.path.join(ROOT, "api", "app.py")
API_DOCKERFILE = os.path.join(ROOT, "api", "Dockerfile")

def ensure_ui_mount(app_py_path):
    if not os.path.exists(app_py_path):
        print(f"[warn] {app_py_path} not found — skipping UI mount patch")
        return False
    with open(app_py_path, "r", encoding="utf-8") as f:
        src = f.read()
    changed = False
    if "from fastapi.staticfiles import StaticFiles" not in src:
        # add import near fastapi imports
        insert_at = src.find("from fastapi")
        if insert_at != -1:
            src = src[:insert_at] + "from fastapi.staticfiles import StaticFiles\n" + src[insert_at:]
        else:
            src = "from fastapi.staticfiles import StaticFiles\n" + src
        changed = True
    # place mount right after app = FastAPI(...)
    m = re.search(r"\n\s*app\s*=\s*FastAPI\([^\)]*\)", src)
    if m and "/ui" not in src:
        ins = '\n\n# serve static SPA at /ui\ntry:\n    app.mount("/ui", StaticFiles(directory="static/ui", html=True), name="ui")\nexcept Exception:\n    pass\n'
        src = src[:m.end()] + ins + src[m.end():]
        changed = True
    if changed:
        with open(app_py_path, "w", encoding="utf-8") as f:
            f.write(src)
        print(f"[ok] Patched UI mount in {app_py_path}")
    else:
        print(f"[ok] UI mount already present")
    return changed

def ensure_static_copy(dockerfile_path):
    if not os.path.exists(dockerfile_path):
        print(f"[warn] {dockerfile_path} not found — skipping Dockerfile patch")
        return False
    with open(dockerfile_path, "r", encoding="utf-8") as f:
        df = f.read()
    if "COPY static /app/static" in df or "COPY api/static /app/static" in df:
        print("[ok] Dockerfile already copies static")
        return False
    # append copy
    df = df + "\n# copy UI static\nCOPY api/static /app/static\n"
    with open(dockerfile_path, "w", encoding="utf-8") as f:
        f.write(df)
    print(f"[ok] Appended static copy to {dockerfile_path}")
    return True

if __name__ == "__main__":
    print("[*] Applying UI integration patch…")
    ensure_ui_mount(API_APP)
    ensure_static_copy(API_DOCKERFILE)
    print("[*] Done.")