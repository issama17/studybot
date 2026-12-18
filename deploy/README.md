# Deploy StudyBot on the Azure VM (RHEL 8, HTTPS for inventairedas.tech)

The Flask app listens on `127.0.0.1:5008` only. Caddy listens on ports 80/443,
serves HTTPS for `inventairedas.tech` and forwards requests to the app.

Ollama stays on `127.0.0.1:11434`. Do not expose port 11434.

## Access model

- Port 80 is open to any IP so Let's Encrypt can complete the HTTP-01 challenge.
- Port 443 is open only to the campus IP `160.178.254.62`.
- Caddy also allows only `160.178.254.62` in the site block (second layer).
- If the campus public IP changes, update the Azure rule and `remote_ip` in
  `deploy/Caddyfile`, then reload Caddy.

## 1. DNS and Azure firewall

1. Point `inventairedas.tech` (A record) to 158.158.19.206 (VM public IP).
2. In the Azure network security group, add inbound rules:
   - TCP 80 from `Any` -> Allow (Let's Encrypt HTTP-01 and HTTP to HTTPS redirect)
   - TCP 443 from `160.178.254.62/32` -> Allow
   - Remove any wider allow rule for 443
   - Keep 5008 and 11434 closed
3. Check on the VM that Ollama is bound to localhost only:

   ```bash
   ss -lntp | grep 11434   # expect 127.0.0.1:11434
   ```

## 2. App setup on the VM

```bash
sudo dnf install -y git python3 python3-pip
cd /home/qradar/studybot2
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
deactivate
```

Create the session secret file:

```bash
sudo tee /etc/studybot.env > /dev/null <<'EOF'
STUDYBOT_SECRET=change-me-to-a-long-random-string
STUDYBOT_USER_1=Issam
STUDYBOT_PASS_1=StudyBot-Issam-2026!
STUDYBOT_USER_2=Reda
STUDYBOT_PASS_2=StudyBot-Reda-2026!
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

```bash
cd /home/qradar/studybot2
sudo cp deploy/studybot.service /etc/systemd/system/studybot.service
sudo systemctl daemon-reload
sudo systemctl enable --now studybot
sudo systemctl status studybot
curl -I http://127.0.0.1:5008/login
```

## 4. SELinux and firewalld

```bash
getenforce
sudo setsebool -P httpd_can_network_connect 1

sudo firewall-cmd --permanent --add-service=http
sudo firewall-cmd --permanent --add-service=https
sudo firewall-cmd --reload
sudo firewall-cmd --list-all
```

## 5. Caddy with automatic HTTPS

```bash
sudo dnf install -y 'dnf-command(copr)'
sudo dnf copr enable -y @caddy/caddy
sudo dnf install -y caddy

sudo cp deploy/Caddyfile /etc/caddy/Caddyfile
sudo caddy validate --config /etc/caddy/Caddyfile
sudo systemctl enable --now caddy
sudo systemctl reload caddy
sudo systemctl status caddy
```

## 6. Test

From a campus machine:

```bash
curl -I https://inventairedas.tech/login
curl -I http://inventairedas.tech/login   # should redirect to https
```

From a non-campus network (for example phone on mobile data), HTTPS must not
open the portal.

## 7. Update later

```bash
cd /home/qradar/studybot2
git pull
sudo systemctl restart studybot
```

## Notes

- The login checks the account list from `/etc/studybot.env` (or the two default
  demo accounts `Issam` and `Reda`). The student/course data is fictional. Keep the
  "Démonstration pédagogique" banner.
- The app runs with 2 gunicorn workers. The in-memory message counter (`LOG`) is
  per worker, so the counter can show slightly different numbers on refresh.
  This is fine for a demo. For an exact counter, use 1 worker or move it to a file.
