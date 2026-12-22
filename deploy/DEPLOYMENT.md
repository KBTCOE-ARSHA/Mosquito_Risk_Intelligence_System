# ARSHA deployment runbook (single VM)

## Scope — reconciled 26 October 2026

This incoming stack is for Chatbot/Ollama and the React frontend through Caddy. It is a procedure, not evidence of a running deployment. The existing private Ubuntu `mosquito-storage-pilot` is separately defined in [ubuntu/compose.yaml](ubuntu/compose.yaml) and documented in [storage operations](../Documentation/UBUNTU_STORAGE_PILOT.md). That pilot runs storage FastAPI, PostgreSQL/PostGIS and private evidence, publishing its API only on loopback `8091`; it does not run Chatbot or Ollama and remains separate from WebODM.

The `arsha` stack below has separate SQLite databases, uploads and retrieval indexes in `arsha-data`, plus Ollama models and caches. Only Caddy publishes ports. **Its current `/api/*` handler forwards to Chatbot `app:8000`, so storage/LunchBox/aerial requests are unconnected and unsupported by this stack.** The diagram describes the checked-in Caddy configuration, not the combined development routing.

For the supported local combined setup, use [the README](../Readme.md#connect-both-backends-locally): Vite sends `/api/*` to `STORAGE_API_TARGET` (default `8091`, prefix stripped) and adds `/chatbot` to legacy Chatbot routes on the same main backend. Its optional adapter uses backend `CHATBOT_BASE_URL` (default `8000`). The current Caddy file does not implement this adapter routing. See [service setup and failure containment](../Documentation/CHATBOT_SERVICE.md). These Vite settings do not configure Caddy or persist routing into static bundles.

A combined deployment still needs a reviewed private storage upstream/access design, separate credential handling, aerial migration 003/package/import validation, and integration acceptance. Chatbot staff identities and citizen-report/candidate workflows remain separate from pilot/aerial cases; shared navigation does not synchronize them. No deployment or pilot exposure is part of the merge/routing work. The commands below are for a separately authorized Chatbot deployment.

Status and evidence live in `Chatbot/TASKS.md` → **P0**. This file is just the procedure.

```
Internet ──443──> Caddy (TLS, React dashboard, path allow-list)
                    ├─ /api/*  ──strip /api──> app:8000 (FastAPI)
                    ├─ /ui /dashboard /ask /auth/* /reports* ... ──> app:8000
                    └─ everything else ──> React SPA (/srv)
                  app:8000 ──> ollama:11434 (llama3.2:3b)       [internal network only]
Volumes: arsha-data (SQLite DBs, uploads, Chroma) · ollama-models · hf-cache · caddy-data (certs)
```

## 1. VM (Oracle Cloud Always Free, manual)

1. Create an account (card verification; Always Free resources are not charged). Note your **home region**.
2. Compute → Instance: image **Ubuntu 24.04 (aarch64)**, shape **VM.Standard.A1.Flex, 2 OCPU / 12 GB** (do not
   exceed the Always Free total), boot volume 100 GB. "Out of host capacity" → retry another AD or later.
3. VCN security list: ingress TCP 80 and 443 from 0.0.0.0/0 (22 from your IP only).
4. On the VM, Ubuntu's iptables also blocks 80/443 by default:
   ```bash
   sudo iptables -I INPUT 6 -p tcp -m multiport --dports 80,443 -j ACCEPT && sudo netfilter-persistent save
   ```
5. Install Docker: `curl -fsSL https://get.docker.com | sudo sh && sudo usermod -aG docker $USER` (re-login).

## 2. Configure and start

```bash
git clone <repo> arsha && cd arsha/deploy
cp .env.example .env    # set ARSHA_HOST, e.g. 203-0-113-7.sslip.io (your public IP with dashes)
docker compose up -d --build ollama app
docker compose exec ollama ollama pull llama3.2:3b
docker compose exec ollama ollama pull qwen2.5-vl:3b      # optional: advisory report vision
docker compose exec app python scripts/bootstrap.py      # DBs + Chroma index (downloads embedding models once)
docker compose exec app python scripts/bootstrap.py --check
docker compose up -d --build caddy                       # obtains the TLS certificate
```

First staff admin (token typed in the shell only, never committed; share out of band):

```bash
read -rs ADMIN_TOKEN && docker compose exec -e ADMIN_TOKEN="$ADMIN_TOKEN" app python -m src.staff_cli bootstrap --name "ARSHA Admin"
```

Further staff: `python -m src.staff_cli create --name ... --role field_worker --scope-zones "West" --admin-token ...`.

## 3. Verify (record results in TASKS.md P0.4–P0.7)

```bash
curl -s https://$ARSHA_HOST/health/ready          # 200, vector_count > 0, ollama.available true
curl -s -o /dev/null -w '%{http_code}\n' https://$ARSHA_HOST/api/docs   # 404
docker compose exec app python eval/demo_questions.py http://127.0.0.1:8000
docker stats --no-stream
```

From an external browser: `https://$ARSHA_HOST/` → **ARSHA Assistant** (chat) and **Staff review** (`/dashboard`).

## 4. Operations

- Restart: `docker compose restart` · logs: `docker compose logs -f app` · update: `git pull && docker compose up -d --build`.
- All services use `restart: unless-stopped`; after a VM reboot Docker brings them back (enable with `sudo systemctl enable docker`).
- First answer after a restart loads the model and embeddings (≈ 1 min on a cold CPU host).
- Backup (stop the app briefly so SQLite files are consistent):
  ```bash
  docker compose stop app
  docker run --rm -v arsha_arsha-data:/d -v "$PWD":/b alpine tar czf /b/arsha-data-$(date +%F).tgz -C /d .
  docker compose start app
  ```
  Restore: stop app, `tar xzf` into the same volume, start app. Keep copies off the VM.
- Oracle reclaims idle Always Free instances (7-day p95 CPU, network and memory all < 20%). Watch utilisation.
