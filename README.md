# llama-docker

箱に1台の共有の埋め込みサーバー。いまの中身は埋め込みモデル `bge-m3`（1024次元）を1本だけで、OpenAI 互換の `/v1/embeddings` を出す。
実装は [llama.cpp](https://github.com/ggml-org/llama.cpp) 公式のサーバーイメージ（`ghcr.io/ggml-org/llama.cpp:server-b12004`、arm64 あり）だが、
**名前には実装名を出さない**（下の「名前の付け方」）。将来ほかの実装に替えても、使う側（hindsight-docker、honcho-docker）は何も変えずに済むようにするため。

> **下書き（2026-10-30）。まだ起動していない。**いま bge-m3 を出しているのは [ollama-docker](https://github.com/takano32/ollama-docker) の ollama。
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
| メモリ上限 | `2g`（`LLAMA_EMBED_MEM_LIMIT`） |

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
`up` のたびに 1.16GB の sha256 を取り直す（重みが壊れていれば落とし直す。この箱で何秒かかるかはまだ測っていない）。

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
