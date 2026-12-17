# Deploy StudyBot on the Azure VM (HTTPS for inventairedas.tech)

The Flask app listens on `127.0.0.1:5008` only. Caddy listens on ports 80/443,
serves HTTPS for `inventairedas.tech` and forwards requests to the app.

Ollama stays on `127.0.0.1:11434`. Do not expose port 11434.

## 1. DNS and firewall

1. Point `inventairedas.tech` (A record) to the public IP of the Azure VM.
2. In the Azure network security group, allow inbound TCP 80 and 443 from the
   campus IP range (or your chosen rule). Keep 5008 and 11434 closed.
3. Check on the VM that Ollama is bound to localhost only:

   ```bash
   ss -lntp | grep 11434   # expect 127.0.0.1:11434
   ```

## 2. App setup on the VM

```bash
cd /home/azureuser/studybot
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

Create the session secret file:

```bash
sudo tee /etc/studybot.env > /dev/null <<'EOF'
STUDYBOT_SECRET=change-me-to-a-long-random-string
EOF
sudo chmod 600 /etc/studybot.env
```

Make sure the demo models are pulled:

```bash
ollama pull qwen2.5:3b
ollama pull qwen3:8b
ollama pull qwen2.5:7b
```

## 3. systemd service

Edit `deploy/studybot.service` if the user or folder is different, then:

```bash
sudo cp deploy/studybot.service /etc/systemd/system/studybot.service
sudo systemctl daemon-reload
sudo systemctl enable --now studybot
sudo systemctl status studybot
curl -I http://127.0.0.1:5008/login
```

## 4. Caddy with automatic HTTPS

```bash
sudo apt install -y debian-keyring debian-archive-keyring apt-transport-https curl
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' \
  | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' \
  | sudo tee /etc/apt/sources.list.d/caddy-stable.list
sudo apt update && sudo apt install -y caddy

sudo cp deploy/Caddyfile /etc/caddy/Caddyfile
sudo systemctl reload caddy
sudo systemctl status caddy
```

Test from a campus machine:

```bash
curl -I https://inventairedas.tech/login
curl -I http://inventairedas.tech/login   # should redirect to https
```

## 5. Update later

```bash
cd /home/azureuser/studybot
git pull
sudo systemctl restart studybot
```

## Notes

- The login is fake by design: any name and password open the portal, and the
  student/course data is fictional. Keep the "Démonstration pédagogique" banner.
- The app runs with 2 gunicorn workers. The in-memory message counter (`LOG`) is
  per worker, so the counter can show slightly different numbers on refresh.
  This is fine for a demo. For an exact counter, use 1 worker or move it to a file.
