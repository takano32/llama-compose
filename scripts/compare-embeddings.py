#!/usr/bin/env python3
"""旧（ollama）と新（llama-embed）に同じ文を通してベクトルを比べる。標準ライブラリだけ。

使い方: python3 scripts/compare-embeddings.py [OLD_URL] [NEW_URL]
  既定は旧 http://127.0.0.1:11434/v1/embeddings、新 http://127.0.0.1:8081/v1/embeddings、model は bge-m3。

出すもの: 同じ文どうしのコサイン・次元・ノルム、異なる文どうしのコサインの分布（旧、新、差）と相関、
input に16件のバッチ。長文3本は 2048 トークン以下に収めてある（新は 2048 を超えると HTTP 500。README）。
2 コアの箱では長文とバッチに数分かかる（2026-10-30 は ollama が別の処理と取り合って 684 秒）。
"""
import json, math, sys, time, urllib.request

OLD = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:11434/v1/embeddings"
NEW = sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:8081/v1/embeddings"
MODEL = "bge-m3"

LONG_JA = ("埋め込みサーバーは文を固定長のベクトルに変える。検索ではクエリと文書のベクトルのコサイン類似度を比べ、"
           "近いものから順に返す。重みが同じでも、トークナイザーやプーリング、正規化の違いで値はずれうる。")
LONG_EN = ("An embedding server maps text to a fixed-length vector. Retrieval compares the cosine similarity "
           "between the query vector and document vectors and returns the nearest ones first. ")

texts = [
    "鎌倉に行くのはいつ？",
    "来週の火曜日に鎌倉へ出かける予定。",
    "埋め込みサーバーを入れ替える",
    "PostgreSQL の vacuum が遅い",
    "今日の昼はカレーにした",
    "猫が窓から外を見ている",
    "明日は雨らしい",
    "The quick brown fox jumps over the lazy dog.",
    "Embedding servers return float vectors.",
    "あ",
    "a",
    "Hindsight の足切りは 0.3 で、Honcho は 1024 次元の列を使う。",
    LONG_JA * 28,                       # 日本語の長文
    (LONG_EN * 40).strip(),             # 英語の長文
    (LONG_JA + LONG_EN) * 17,           # 混ぜた長文
]

def post(url, inp):
    req = urllib.request.Request(url, data=json.dumps({"model": MODEL, "input": inp}).encode(),
                                 headers={"Content-Type": "application/json"})
    t = time.time()
    d = json.load(urllib.request.urlopen(req, timeout=600))
    dt = time.time() - t
    vs = [x["embedding"] for x in sorted(d["data"], key=lambda x: x["index"])]
    return vs, dt, d.get("usage", {})

def norm(v): return math.sqrt(sum(x * x for x in v))
def cos(a, b): return sum(x * y for x, y in zip(a, b)) / (norm(a) * norm(b))

def rank(xs):
    o = sorted(range(len(xs)), key=lambda i: xs[i]); r = [0.0] * len(xs)
    for k, i in enumerate(o): r[i] = k
    return r
def pearson(a, b):
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    return num / math.sqrt(sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b))

# 1本ずつ
old1, new1, tok = [], [], []
for t in texts:
    a, _, ua = post(OLD, t); b, _, ub = post(NEW, t)
    old1.append(a[0]); new1.append(b[0]); tok.append((ua.get("prompt_tokens"), ub.get("prompt_tokens")))

print("## 同じ文どうし（1本ずつ）")
print("| # | 文（先頭） | 字数 | tokens 旧/新 | cos | dim 旧/新 | norm 旧 | norm 新 | max|差| |")
print("|---|---|---|---|---|---|---|---|---|")
mins = []
for i, (t, a, b) in enumerate(zip(texts, old1, new1)):
    c = cos(a, b); mins.append(c)
    md = max(abs(x - y) for x, y in zip(a, b))
    print(f"| {i} | {t[:18].replace('|','/')} | {len(t)} | {tok[i][0]}/{tok[i][1]} | {c:.6f} | {len(a)}/{len(b)} | {norm(a):.6f} | {norm(b):.6f} | {md:.2e} |")
print(f"\n最小 cos = {min(mins):.6f}")

# 異なる文どうし
pairs = [(i, j) for i in range(len(texts)) for j in range(i + 1, len(texts))]
co = [cos(old1[i], old1[j]) for i, j in pairs]
cn = [cos(new1[i], new1[j]) for i, j in pairs]
diff = [y - x for x, y in zip(co, cn)]
def q(xs, p): s = sorted(xs); return s[min(len(s) - 1, int(p * (len(s) - 1) + 0.5))]
print(f"\n## 異なる文どうし（{len(pairs)} 組）")
print("| | min | p25 | median | p75 | max | mean |")
print("|---|---|---|---|---|---|---|")
for name, xs in (("旧", co), ("新", cn), ("新−旧", diff)):
    print(f"| {name} | {min(xs):.6f} | {q(xs,.25):.6f} | {q(xs,.5):.6f} | {q(xs,.75):.6f} | {max(xs):.6f} | {sum(xs)/len(xs):.6f} |")
print(f"\nPearson = {pearson(co, cn):.8f}  Spearman = {pearson(rank(co), rank(cn)):.8f}  max|新−旧| = {max(abs(d) for d in diff):.2e}")
print("例（先頭6組）:")
for (i, j), x, y in list(zip(pairs, co, cn))[:6]:
    print(f"  [{i},{j}] 旧 {x:.6f} 新 {y:.6f}")

# バッチ16件
batch = (texts + texts)[:16]
ob, to, _ = post(OLD, batch); nb, tn, _ = post(NEW, batch)
print(f"\n## バッチ（input に {len(batch)} 件）")
print(f"返った件数 旧/新 = {len(ob)}/{len(nb)}、時間 旧 {to:.2f}s 新 {tn:.2f}s")
bc = [cos(a, b) for a, b in zip(ob, nb)]
print(f"旧バッチ vs 新バッチ cos: min {min(bc):.6f} max {max(bc):.6f}")
sc = [cos(nb[k], new1[k % len(texts)]) for k in range(16)]
so = [cos(ob[k], old1[k % len(texts)]) for k in range(16)]
print(f"新バッチ vs 新1本ずつ cos: min {min(sc):.6f}／旧バッチ vs 旧1本ずつ cos: min {min(so):.6f}")
