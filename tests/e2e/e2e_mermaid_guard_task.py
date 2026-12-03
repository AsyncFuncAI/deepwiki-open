#!/usr/bin/env python3
"""E2E: echter Wiki-Task-Lauf gegen gepatchtes DeepWiki (Patch 0004).

Läuft gegen das echte Produkt (Container mit gepatchtem Source, echter
litellm-Proxy als LLM/Embedding-Backend, echtes öffentliches GitHub-Repo).
Kein Stub, kein Mock (CLAUDE.md 5c).

Ablauf:
  1. POST /wiki/tasks für ein öffentliches Repo (Driver-Kontrakt).
  2. Poll /wiki/tasks/{id} bis terminaler Status; Timeout konfigurierbar.
  3. GET /api/wiki_cache (echte Route aus api/routers/wiki.py) und prüfe
     jeden ```mermaid```-Block der Seiten mit api.mermaid_guard.diagram_errors
     auf dem nach sanitize_content behandelten Text: dürfen keine Fehler
     bleiben (Guard + Modell-Reparatur-Runde am Produktionslauf bewiesen).

Env:
  DEEPWIKI_API_URL       default http://127.0.0.1:8001
  E2E_OWNER / E2E_REPO   default ulbi / SortImages (öffentlich, kein Token)
  E2E_TASK_TIMEOUT_SECS  default 900
  GITHUB_TOKEN           optional (öffentliches Repo)

Exit 0 nur wenn alle Schritte PASS.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request

API = os.environ.get("DEEPWIKI_API_URL", "http://127.0.0.1:8001")
OWNER = os.environ.get("E2E_OWNER", "ulbi")
REPO = os.environ.get("E2E_REPO", "SortImages")
TASK_TIMEOUT = int(os.environ.get("E2E_TASK_TIMEOUT_SECS", "900"))
POLL_INTERVAL = int(os.environ.get("E2E_TASK_POLL_INTERVAL_SECS", "15"))

results = []


def record(name, ok, detail):
    results.append((name, ok))
    print(f"{'PASS' if ok else 'FAIL'} {name}: {detail}", flush=True)


def http_json(path, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(
        f"{API}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST" if data is not None else "GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, {"_raw": e.read().decode(errors="replace")}
    except Exception as e:  # noqa: BLE001
        return 0, {"_raw": str(e)}


def main():
    status, resp = http_json("/wiki/tasks", {
        "repo_url": f"https://github.com/{OWNER}/{REPO}",
        "type": "github",
        "token": os.environ.get("GITHUB_TOKEN") or None,
        "provider": "litellm",
        "model": "general-free",
        "language": "en",
        "owner": OWNER,
        "repo": REPO,
        "comprehensive": True,
    })
    task_id = resp.get("task_id") if isinstance(resp, dict) else None
    record("post_task", status in (200,) and bool(task_id),
           f"http={status} task_id={task_id} body={str(resp)[:300]}")
    if not task_id:
        return 1

    start = time.time()
    final = None
    while time.time() - start < TASK_TIMEOUT:
        _, ts = http_json(f"/wiki/tasks/{task_id}")
        final = ts if isinstance(ts, dict) else {}
        st = final.get("status")
        if st in ("completed", "failed", "error"):
            break
        print(f"poll status={st} elapsed={int(time.time()-start)}s", flush=True)
        time.sleep(POLL_INTERVAL)
    ok_final = final and final.get("status") == "completed"
    record("task_completed", bool(ok_final),
           f"status={final and final.get('status')} after {int(time.time()-start)}s")
    if not ok_final:
        print(json.dumps(final)[:2000], flush=True)
        return 1

    pages_total = final.get("pages_total") or len(final.get("pages") or [])
    record("pages_present", pages_total > 0, f"pages_total={pages_total}")

    from api import mermaid_guard as mg

    status_c, cached = http_json(
        f"/api/wiki_cache?owner={OWNER}&repo={REPO}&repo_type=github&language=en"
    )
    gp = (cached or {}).get("generated_pages") or {}
    record("cache_fetch", status_c == 200 and len(gp) > 0,
           f"http={status_c} generated_pages={len(gp)}")

    bad_pages = []
    checked_blocks = 0
    for pid, page in gp.items():
        content = page.get("content", "")
        sanitized = mg.sanitize_content(content)
        for i, block in enumerate(mg._BLOCK_RE.findall(sanitized)):
            checked_blocks += 1
            errs = mg.diagram_errors(block)
            if errs:
                bad_pages.append((pid, errs[:2]))
                print(f"BLOCK ERRORS page={pid} idx={i}: {errs[:2]}", flush=True)

    record(
        "mermaid_blocks_validate",
        checked_blocks > 0 and not bad_pages,
        f"checked={checked_blocks} faulty_pages={len(bad_pages)}",
    )
    return 0 if all(ok for _, ok in results) else 1


if __name__ == "__main__":
    sys.exit(main())
