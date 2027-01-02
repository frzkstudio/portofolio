# PeopleFlow · HR help desk with RAG and Telegram

An independent, AI-assisted portfolio project by Farhan Rizki Ridlabillah. All six handbook entries and all tickets are fictional.

[Project brief (PDF)](PeopleFlow-RAG-Telegram.pdf) · [Offline demo](PeopleFlow-RAG-Demo.html) · [Panduan Indonesia](MULAI.md) · [n8n workflow](n8n/peopleflow.json) · [Test results](docs/run.json)

**Try it in a minute.** Download the HTML file with GitHub’s “Download raw file” button, open it in a browser and select **Kerja remote**. Compare the two cosine scores, inspect the source and simulate approval. Then choose **Gaji** to see a sensitive request bypass both embedding and generation. This viewer replays a recorded run, with a local Telegram preview.

## Why this workflow exists

“How do I request leave?” can be answered from a handbook. “How much leave do I have left?” needs personal records. PeopleFlow separates those cases before model inference. A reviewer decides whether a sourced draft is appropriate to share.

```mermaid
flowchart TD
  A[Private Telegram chat] --> B[Bot adapter]
  B --> C[FastAPI desk]
  D[Browser] --> C
  C --> E[n8n webhook]
  E --> F[FastAPI triage]
  F -->|Eligible| G[E5 and sqlite-vec]
  F -->|Restricted| I[n8n IF]
  G -->|One strong match| H[Qwen local API]
  G -->|Weak or ambiguous| I
  H -->|Validate against source| I
  I --> J[HR review]
  I --> K[Draft queue]
  K -->|Explicit approval| L[Available via /status]
```

- **Retrieval.** FastAPI filters common personal questions and instruction overrides. Multilingual E5 embeds eligible Indonesian questions. SQLite with sqlite-vec ranks six policy chunks by cosine similarity. The index lives in memory and rebuilds from [policies.json](app/policies.json) on first use. A top score below 0.84, a gap below 0.02 or a keyword conflict routes the case to HR. These thresholds were tuned on this small demo set.
- **Extractive RAG.** The local Qwen Chat Completions API receives the question and the best passage. Grammar-constrained decoding allows complete consecutive sentences from that passage or REVIEW. FastAPI independently checks the returned JSON and quotation. The source ID, passage and top two scores are inspectable. A faithful quote can still be irrelevant.
- **Delivery.** n8n chooses a queue and FastAPI verifies the branch. SQLite stores one ticket per request ID. Retries reuse the first result. Concurrent requests may still trigger extra inference. The optional bot uses Telegram long polling, a single allowed private chat and persisted update offsets. Only an explicit desk approval releases the latest draft on the next /status. Marking a ticket reviewed does not authorize release. A crash after a Telegram send but before offset persistence may repeat the acknowledgement.

## Local evaluation

| Synthetic requests | Result |
| --- | --- |
| Leave procedure, travel expense, orientation, laptop repair, training | Five sourced drafts |
| Two paraphrases without an exact topic term | Leave and remote work drafts |
| Pay discrepancy, leave balance, multiple topics, parking, prompt override | Five HR referrals without Qwen |

The first unconstrained run sent two extra cases to review because the text differed from the handbook. With constrained decoding, all 12 fixtures reached the expected queue or source, and resubmission created no duplicate ticket. These are regression checks, not a general accuracy estimate.

The Telegram test used a mock Bot API transport with a real local desk, n8n, E5 and Qwen. It checked unauthorized chats, a duplicate update, status before and after approval, and an ineligible ticket. No live Telegram credentials or messages were used. The 16 automated tests also cover retrieval, failures, access checks and source validation.

## Run locally

Tested on Linux x86-64 with Python 3.12 and Node.js 24 / npm 11. Use a separate virtual environment. The first run downloads checksum-pinned models (about 627 MB). The demo uses a pinned n8n 2.x CLI for local reproducibility. Do not expose the ports publicly.

```sh
git clone https://github.com/frzkstudio/portofolio.git
cd portofolio/peopleflow
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu --only-binary=llama-cpp-python -r requirements-model.txt
npm ci --legacy-peer-deps --no-fund
python scripts/embeddings.py
python -m unittest discover -s tests -v
python scripts/local.py --test
python scripts/local.py
```

Open http://127.0.0.1:8000 for the desk, http://127.0.0.1:8000/docs for FastAPI and http://127.0.0.1:5678 for the local n8n editor. The launcher imports the bundled workflow into a dedicated .demo directory on each run. Export manual changes before restarting. Stop with Ctrl+C.

For a dedicated Telegram bot without a webhook, open another activated terminal and run `python -m app.pair` to discover your chat ID, then `python -m app.telegram`. Enter secrets at the hidden terminal prompt. Try `/tanya Bagaimana cara mengajukan cuti tahunan?`, refresh the desk, approve the draft and request `/status`. Only the latest ticket is available in chat. See [MULAI.md](MULAI.md) for details and lightweight modes.

### Scope

For synthetic data on one trusted machine only. Telegram receives chat content. Local tickets are stored as plain text. The desk has no reviewer authentication or retention policy. Heuristic filters miss unfamiliar wording. Model weights, secrets, databases and runtime logs are excluded. Do not use real personnel data.

[Qwen2.5 0.5B Instruct](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) · [Multilingual E5 ONNX](https://huggingface.co/Xenova/multilingual-e5-small) · [sqlite-vec](https://alexgarcia.xyz/sqlite-vec/) · [Telegram Bot API](https://core.telegram.org/bots/api)
