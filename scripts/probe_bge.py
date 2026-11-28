"""Probe CGU AIR: which models are served, and does bge-m3 embed zh/vi/th/en text? Never prints the key."""
import sys
import time
from pathlib import Path

import numpy as np

repo = Path(sys.argv[1])
sys.path.insert(0, str(repo))
from backend.deps import CGU_BASE_URL, get_llm_client  # noqa: E402  (loads .env)

client = get_llm_client()
print("base_url:", CGU_BASE_URL)

# 1) model list
try:
    ids = sorted(m.id for m in client.models.list().data)
    print(f"models served: {len(ids)}")
    print("embedding-like:", [i for i in ids if any(k in i.lower() for k in ("embed", "bge", "e5", "gte", "minilm", "nomic"))])
    print("all:", ids)
except Exception as exc:  # noqa: BLE001
    print("models.list failed:", type(exc).__name__, str(exc)[:200])

# 2) embeddings with bge-m3, the model planned for hybrid retrieval (two common names)
TEXTS = {
    "en": "When is the dormitory application deadline?",
    "vi": "Khi nào hết hạn đăng ký ký túc xá?",
    "zh": "宿舍申請什麼時候截止？",
    "th": "หมดเขตสมัครหอพักเมื่อไหร่",
    "zh_notice": "請於115年11月20日前完成宿舍線上申請，逾期恕不受理。",
}
for model in ("bge-m3:latest", "bge-m3"):
    try:
        t0 = time.perf_counter()
        resp = client.embeddings.create(model=model, input=list(TEXTS.values()))
        ms = (time.perf_counter() - t0) * 1000
        vecs = np.array([d.embedding for d in resp.data], dtype=np.float32)
        vecs /= np.linalg.norm(vecs, axis=1, keepdims=True)
        print(f"\n[{model}] OK  dim={vecs.shape[1]}  batch={len(vecs)}  latency={ms:.0f} ms")
        keys = list(TEXTS)
        zn = keys.index("zh_notice")
        for k, v in zip(keys, vecs):
            if k != "zh_notice":
                print(f"  cosine({k:2s} question, zh notice) = {float(v @ vecs[zn]):.3f}")
        break
    except Exception as exc:  # noqa: BLE001
        print(f"\n[{model}] FAILED: {type(exc).__name__}: {str(exc)[:300]}")
