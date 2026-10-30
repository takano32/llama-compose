# llama-docker

箱に1台の共有の埋め込みサーバー。いまの中身は埋め込みモデル `bge-m3`（1024次元）を1本だけで、OpenAI 互換の `/v1/embeddings` を出す。
実装は [llama.cpp](https://github.com/ggml-org/llama.cpp) 公式のサーバーイメージ（`ghcr.io/ggml-org/llama.cpp:server-b12004`、arm64 あり）だが、
**名前には実装名を出さない**（下の「名前の付け方」）。将来ほかの実装に替えても、使う側（hindsight-docker、honcho-docker）は何も変えずに済むようにするため。

> **下書き（2026-10-30）。横に立てて ollama と比べたところまで（下の「2026-10-30 に横に立てて測ったこと」）。使う側はまだ向け替えていない。**いま使う側に bge-m3 を出しているのは [ollama-docker](https://github.com/takano32/ollama-docker) の ollama。
> 切り替えの手順は下の「ollama からの切り替え（まだやっていない）」。

| 項目 | 値 |
|---|---|
| compose のプロジェクト | `llama` |
| サービス／コンテナ | `embed`／`llama-embed` |
| 使う側から見る口 | external network `llama` 上の `http://llama-embed:8080/v1`（`/v1/embeddings`） |
| ホストからの口 | `127.0.0.1:8081`（`.env` の `LLAMA_EMBED_PORT`。試験用。外には開けない） |
| model 欄 | `--alias bge-m3`。使う側は今と同じ `bge-m3` を送ればよい |
| プロセス名 | `bge-m3-embed`（実行ファイルへの symlink の名前。`ps` と `/proc/<pid>/comm` に出る） |
| 重み | 自前のボリューム `llama_models` の `bge-m3-f16.gguf`（sha256 `daec91ff…3062c`＝ollama の `bge-m3:latest` の blob と同じ） |
| イメージ | `.env` の `LLAMA_IMAGE`（既定 `ghcr.io/ggml-org/llama.cpp:server-b12004`、build 12004、commit 3c809f443） |
| 引数 | `--embedding -c 4096 -np 1 -b 2048 -ub 2048 --flash-attn auto --no-webui --offline` |
| メモリ上限 | `2g`（`LLAMA_EMBED_MEM_LIMIT`）。2026-10-30 の実測で cgroup の peak 1.17GiB（うち重みの mmap のページキャッシュが大半）、anon の最大 134MiB で、足りている |

## 使い方

```sh
cd ~/opt/llama-docker
cp .env.example .env               # 既定のままでよければ省いてもよい（鍵は要らない）
docker compose up -d               # 初回は fetch が重み 1.16GB を落として sha256 を確かめてから embed が上がる
docker compose logs fetch          # 2回目以降は "ok: /models/bge-m3-f16.gguf" で何もせず終わる
curl -s http://127.0.0.1:8081/health
curl -s http://127.0.0.1:8081/v1/embeddings -H 'Content-Type: application/json' -d '{"model":"bge-m3","input":"テスト"}'
docker compose down                # -v を付けなければ重み（llama_models）は残る
```

`fetch` は重みを落として確かめるだけの一回きりのサービス（`restart: "no"`）。`embed` は `fetch` が成功して終わるのを待ってから上がる。
`up` のたびに 1.16GB の sha256 を取り直す（重みが壊れていれば落とし直す）。2026-10-30 にこの箱で `docker compose run --rm --no-deps fetch` を測ったら、重みがあるときは5.5秒で "ok" を出して終わった。

## 名前の付け方

方針は「実装名（cpp、llama.cpp、llama-server）を名前に出さない。用途で名付ける」。中身を替えたときに直す場所を、このリポの中（`LLAMA_IMAGE` と `embed` の引数）だけに閉じるため。

| 名前 | 値 | 理由 |
|---|---|---|
| ディレクトリ／リポ | `llama-docker` | takano32 指定。~/opt の `<名前>-docker` の並び |
| compose のプロジェクト | `llama` | ボリューム名の接頭辞になる（`llama_models`） |
| network | `llama` | 使う側が `external: true` で参照する固定名。実装を替えても変えない |
| サービス | `embed` | 用途。将来 `llm`、`mcp` を並べても読める |
| コンテナ／ホスト名 | `llama-embed` | 使う側の URL に入る名前。サービス名 `embed` だけだと、network `llama` に参加したほかのプロジェクトのサービス名と取り合いうる（compose はサービス名を参加した全 network の DNS に載せる。honcho の `api` なども載る）ので、プロジェクト名を前に付けた。モデル名（bge-m3）も入れない＝モデルを替えても URL は変わらない（次元が変わるなら使う側の設定はどのみち要る） |
| 中のポート | `8080` | イメージの既定（healthcheck の既定もここ）。ollama の 11434 には合わせない（ollama の名残になるので） |
| ホストのポート | `127.0.0.1:8081` | ollama（11434、11435）と同時に立てても取り合わない。横に立てて比べる手順で使う |
| プロセス名 | `bge-m3-embed` | `ps` で何が動いているかが分かる名前。実装名（llama-server）が `ps` に出ないよう、symlink を張ってそれで exec する。名前は `.env` の `LLAMA_EMBED_PROC_NAME` |
| ボリューム | `llama_models` | ollama のボリューム（`ollama_models`）に依存しない自前の置き場 |
| `.env` の変数 | `LLAMA_*` | プロジェクト名で揃える。イメージは `LLAMA_IMAGE` に参照ごと持たせ、実装の版の変数名（`LLAMA_CPP_TAG` のような）にしない |

## 重みの置き場と、なぜ Hugging Face から落とすか

重みは自前のボリューム `llama_models` に置き、ollama のボリュームには依存しない（ollama を消しても動く）。
入れ方は2つ考えた。

1. **Hugging Face から落とす（採用、既定）**：`gpustack/bge-m3-GGUF` の `bge-m3-FP16.gguf` を、リポのコミット `2d48f1737679ad900d5c26c5aad5410e9c70fdca` で固定した URL から落とす。
2. ollama の blob を一度だけコピーする：ollama の `bge-m3:latest` の重みは `ollama_models` の中の `models/blobs/sha256-daec91ff…3062c`。

決め手は「ollama のときと同じ重み（＝同じベクトル）を保証できるか」。2026-10-30 に確かめたところ、HF の `bge-m3-FP16.gguf` の LFS の sha256 は
`daec91ffb5dd0c27411bd71f29932917c49cf529a641d0168496c3a501e3062c`、大きさ 1157671200 バイトで、ollama の manifest（`bge-m3:latest`、ID 790764642607）が指す
model の層の digest・大きさとバイト単位で同じだった。つまりどちらで入れても同じファイルになる。それなら、ollama が無い箱でも再現できて、手順が `up` 1回で済む 1 を既定にした。
`fetch` は落としたあとに sha256 を確かめ、合わなければ置かない（`.part` のまま失敗する）ので、HF 側の差し替えや破損があっても違う重みでは起動しない。

回線が使えないとき、または ollama から写したいときは 2 でもよい（同じ sha256 になる。`fetch` は合っていれば何もしない）。

```sh
# ollama_models を読み取り専用で、llama_models に写す（compose より先に作ると、up のときに「Compose が作ったボリュームではない」と警告が出るはず。先に一度 up して fetch を止めてから写すほうが素直）
docker run --rm --network none -v ollama_models:/src:ro -v llama_models:/dst \
  --entrypoint /bin/sh ghcr.io/ggml-org/llama.cpp:server-b12004 -c \
  'cp /src/models/blobs/sha256-daec91ffb5dd0c27411bd71f29932917c49cf529a641d0168496c3a501e3062c /dst/bge-m3-f16.gguf &&
   echo "daec91ffb5dd0c27411bd71f29932917c49cf529a641d0168496c3a501e3062c  /dst/bge-m3-f16.gguf" | sha256sum -c'
```

## 2026-10-16 の llama-cpp-docker から学んだこと

前に一度 [takano32/llama-cpp-docker](https://github.com/takano32/llama-cpp-docker)（network `llama-cpp`、embed／llm／mcp の3本）を作り、同じ夜に ollama へ戻した。
その README によると、戻した理由は「埋め込みと LLM を1つの口で扱える手軽さ」（llama-server は1プロセス1モデルなので2本立てになる）。
もう1つ、埋め込み（embeddinggemma）のコサイン類似度が ollama より一律 0.1 ほど高く出て、Hindsight の足切り（`HINDSIGHT_API_SEMANTIC_MIN_SIMILARITY`）を 0.3 から 0.43 に上げる必要があった
（原因は確かめておらず、ollama 側と GGUF の作りが違うのを疑っていた）。この下書きでの避け方：

- **口が2つになる問題**：いまの用途は埋め込みだけ（ollama に載っているのは `bge-m3:latest` だけ）なので、1本で足りる。LLM を足すときにこの問題がまた出る（下の「将来」）。
- **尺度の問題**：GGUF を ollama と同じファイル（同じ sha256）にし、引数も ollama 0.40.5 が bge-m3 に立てていた子プロセスの起動に合わせた。
  ollama-docker の a040974（2026-10-30、すでに revert 済み）で同じ組み合わせを試したときは、同じ10文のコサインが旧 ollama と10本とも 1.000000 で一致した。
  ただしその構成は消したので、切り替えの前にもう一度測る（下の手順の 2）。

## 将来、小型 LLM や MCP の橋渡しを足すとき

いまは入れていない（用途が埋め込みだけ）。足すときは同じ compose にサービス `llm`（container `llama-llm`）、`mcp`（`llama-mcp`）として並べ、
ホストのポートは 8082、8083 と続ける。口が1モデル1本に分かれる問題（上）は、そのときに1つの口へまとめる手立て（実装側の複数モデル機能や前段の振り分け）を試してから決める。

## ollama からの切り替え（まだやっていない）

前提：いまは hindsight-docker と honcho-docker が external network `ollama` 上の `http://ollama:11434/v1` で bge-m3 を引いている（2026-10-30 に各リポの実ファイルで確かめた行番号を下に書く。触る前に読み直すこと）。
順番は「横に立てる → ベクトルの一致を確かめる → 使う側を1つずつ向け替える → ollama を止める」。ollama のイメージとボリュームは消さない。

### 1. 横に立てる

```sh
cd ~/opt/llama-docker && docker compose up -d     # network llama とボリューム llama_models ができる。ollama（11434）とは取り合わない
docker compose ps                                  # llama-embed が healthy、fetch が Exited (0)
```

### 2. ベクトルの一致を確かめる

同じ文を ollama（127.0.0.1:11434）とこちら（127.0.0.1:8081）に通し、同じ文どうしのコサインを見る。重みは同じファイルなので 1.000000 になるはず。
0.9999 を割ったら切り替えない（2026-10-16 の llama-cpp-docker では尺度が一律 0.1 ずれた）。

```sh
python3 - <<'PY'
import json, math, urllib.request
texts = ["鎌倉に行くのはいつ？", "来週の火曜日に鎌倉へ出かける予定。", "埋め込みサーバーを入れ替える",
         "PostgreSQL の vacuum が遅い", "今日の昼はカレーにした", "猫が窓から外を見ている", "明日は雨らしい",
         "The quick brown fox jumps over the lazy dog.", "Embedding servers return float vectors.", "あ"]
def emb(port):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/embeddings",
        data=json.dumps({"model": "bge-m3", "input": texts}).encode(), headers={"Content-Type": "application/json"})
    return [d["embedding"] for d in sorted(json.load(urllib.request.urlopen(req))["data"], key=lambda d: d["index"])]
a, b = emb(11434), emb(8081)
for t, x, y in zip(texts, a, b):
    c = sum(p*q for p, q in zip(x, y)) / math.sqrt(sum(p*p for p in x) * sum(q*q for q in y))
    print(f"{c:.6f} dim={len(x)}/{len(y)} {t}")
PY
```

### 3. Hindsight を向け替える（~/opt/hindsight-docker）

| ファイル | 行（2026-10-30） | いま | 変えたあと |
|---|---|---|---|
| `.env` | 追記 | （無い。compose.yml 50行目の既定 `http://ollama:11434/v1` が効いている） | `HINDSIGHT_API_EMBEDDINGS_OPENAI_BASE_URL=http://llama-embed:8080/v1` |
| `compose.yml` | 84 | `services.hindsight.networks` の `- ollama` | `- llama` |
| `compose.yml` | 91〜93 | `networks:` の `ollama:` ／ `external: true`（91 はコメント） | `llama:` ／ `external: true`、コメントも llama-docker に |
| `compose.yml` | 48〜50（任意） | 埋め込みの既定 URL とコメントが ollama | 既定を `http://llama-embed:8080/v1` にすれば `.env` の追記は要らない |
| `compose.yml` | 22〜23（任意） | LLM の既定 URL が `http://ollama:11434/v1` | いまは `.env` 28行目（opencode-go）が上書きしているので効いていない。ollama を消すなら既定も直すか消す |
| `README.md` | 9、27〜32 | 「ollama-docker が up していること」 | llama-docker に |

変えないもの：`.env` 26〜27行目（`HINDSIGHT_API_EMBEDDINGS_PROVIDER=openai`、`HINDSIGHT_API_EMBEDDINGS_OPENAI_MODEL=bge-m3`）、
`HINDSIGHT_API_SEMANTIC_MIN_SIMILARITY`（compose.yml 63行目、既定 0.3。手順 2 でベクトルが一致していればそのままでよい）。

```sh
cd ~/opt/hindsight-docker && docker compose up -d   # network が変わるので hindsight が作り直される
docker compose exec hindsight python3 -c "import json,urllib.request as u;r=u.Request('http://llama-embed:8080/v1/embeddings',json.dumps({'model':'bge-m3','input':'テスト'}).encode(),{'Content-Type':'application/json'});print(len(json.load(u.urlopen(r))['data'][0]['embedding']))"   # 1024
```

止まっていた間に失敗した取り込みがあれば `retry-failed.py` で流し直す。

### 4. Honcho を向け替える（~/opt/honcho-docker）

| ファイル | 行（2026-10-30） | いま | 変えたあと |
|---|---|---|---|
| `.env` | 24 | `HONCHO_EMBEDDING_BASE_URL=http://ollama:11434/v1` | `HONCHO_EMBEDDING_BASE_URL=http://llama-embed:8080/v1` |
| `.env.example` | 24〜25 | コメントと同じ URL が ollama | 同じく llama-embed に |
| `compose.yml` | 102（api）、119（deriver） | `networks` の `- ollama` | `- llama` |
| `compose.yml` | 126〜128 | `networks:` の `ollama:` ／ `external: true`（126 はコメント） | `llama:` ／ `external: true` |
| `README.md` | 8 | 「ollama-docker の共有 ollama の bge-m3」 | llama-docker に |

変えないもの：`.env` 25、28行目（`HONCHO_EMBEDDING_MODEL=bge-m3`、`HONCHO_EMBEDDING_DIMENSIONS=1024`）。次元が同じなので DB の列（configure_embeddings）は流し直さない。

```sh
cd ~/opt/honcho-docker && docker compose up -d api deriver   # イメージは作り直さない（honcho-local:dev のまま）
```

api と deriver の中から `http://llama-embed:8080/v1/embeddings` が 1024 次元で返るのを、手順 3 と同じ一行で確かめる。

### 5. ollama を止める

```sh
cd ~/opt/ollama-docker && docker compose stop    # ollama と ollama-mcp。イメージ ollama/ollama:0.40.5 とボリューム ollama_models は残す
```

`down` にしないのは、network `ollama` とボリュームを残して戻しやすくするため。消すのは、しばらく様子を見てから別に決める。

### 戻し方（ollama に戻す）

```sh
cd ~/opt/ollama-docker && docker compose up -d   # ollama と ollama-mcp
# hindsight-docker と honcho-docker の変更を戻す（コミットしていれば git revert、.env は手で元の行に）
cd ~/opt/hindsight-docker && docker compose up -d
cd ~/opt/honcho-docker && docker compose up -d api deriver
cd ~/opt/llama-docker && docker compose stop     # 重み（llama_models）は残る
```

ollama と llama-embed はポートもホスト名も違うので、戻す途中で両方が動いていても衝突しない。

## 2026-10-30 に横に立てて測ったこと

ollama（ollama-docker、`ollama/ollama:0.40.5`）を動かしたまま、`docker compose up -d` で横に立てて測った。使う側（hindsight-docker、honcho-docker）には触っていない。

**起動**

- 初回の `up` は 209 秒。うち `fetch` の取得が 3分15秒（1104MiB、平均 5.6MiB/s）。落としたあとの `sha256sum -c` は `/models/bge-m3-f16.gguf.part: OK`。network `llama`、ボリューム `llama_models` ができた。
- `embed` はプロセス起動から 17.4 秒で `model loaded`。healthcheck は `healthy`。
- `ps` と `/proc/<pid>/comm` は `bge-m3-embed`（`/app/bge-m3-embed --model /models/bge-m3-f16.gguf --alias bge-m3 ...`）。
- 2回目以降の `fetch`（重みがある）は 5.5 秒で `ok: /models/bge-m3-f16.gguf`。

**メモリ**（cgroup の値。長文とバッチ16件を流した間を 0.5 秒おきに取った）

| | 値 |
|---|---|
| 待機中の `docker stats` | 約 720〜745MiB / 2GiB |
| cgroup の `memory.peak` | 1.17GiB（1251958784 バイト） |
| anon（`memory.stat` の anon）の最大 | 134MiB（140124160 バイト）。`RssAnon` の最大 118MiB |
| `memory.events` | `oom 0`、`oom_kill 0`、`max 0` |

大半は重み 1.1GB の mmap のページキャッシュ（file）で、締め付けられれば落とせる側。`mem_limit: 2g` で足りている。

**ベクトル**（比べるスクリプトは `scripts/compare-embeddings.py`）

2048 トークン以下の15文（日本語、英語、1文字、日英混ぜた約2000トークンの長文3本）で、旧（127.0.0.1:11434）と新（127.0.0.1:8081）は次のとおり一致した。

- 同じ文どうしのコサインは15本とも 1.000000、要素ごとの差の最大 1.8e-07。次元は 1024/1024、ノルムは両方 1.000000（正規化済み）。プロンプトのトークン数も15本とも同じ。
- 異なる文どうし105組のコサインの分布は旧新で同じ（min 0.161573、中央値 0.390651、max 0.929570、平均 0.408412）。差の最大 5.4e-09、Pearson と Spearman は 1.00000000。2026-10-16 の llama-cpp-docker で出た「一律 0.1 高い」ずれは出ていない。
- バッチ（`input` に16件）は16件返り、旧バッチと新バッチ、バッチと1本ずつのどの組でもコサイン 1.000000。

**違いが1つある：2048 トークンを超える入力**

- 旧（ollama）は 2048 トークンに切り詰めて返す（2103 トークンの文で `prompt_tokens: 2048`）。ollama のログでは、子の llama-server に 2103 トークンで投げて断られたあと、2048 に切って投げ直している。ollama の API の `truncate` は既定で true（入力の末尾を切る）。
- 新は HTTP 500 `input (2103 tokens) is too large to process. increase the physical batch size (current batch size: 2048)` を返す。llama-server は埋め込みの入力を切り詰めない。
- つまり、2048 トークンを超える入力を送る使い方があると、切り替えた途端にそこだけ失敗する。2026-10-30 08:30〜09:05 の ollama のログでは、Hindsight と Honcho から 2048 トークンを超える入力は来ていなかった（超えたのはこの検証で送った3本だけ）。ただし長い文書を取り込めば来うる。
- 手立ての候補（まだ選んでいない）：`-b`/`-ub` を 4096 に上げる（4096 までは通るが、2049〜4096 トークンでは ollama の「2048 で切った」ベクトルと値が変わり、4096 超はやはり 500）、使う側で切ってから送る、前段に切り詰める小さな中継を置く。
