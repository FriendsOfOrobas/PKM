# Deploying to a Raspberry Pi

CI builds a wheel, ships it to the Pi over SSH, installs it into a virtualenv
and restarts a systemd unit. If the new build fails its health check the
script reinstalls the previous wheel, so a bad deploy leaves the Pi serving the
last good build rather than nothing.

Everything is pure Python, so no compiler is needed on the Pi and the same
wheel works on armhf and arm64.

## One-time setup on the Pi

### 1. Service account and directories

```bash
sudo useradd --system --home /opt/pkm --shell /usr/sbin/nologin pkm
sudo mkdir -p /opt/pkm/data
sudo apt install -y python3-venv curl
```

Pick a deploy user (the account CI logs in as). It needs to own `/opt/pkm` so
it can write the virtualenv and the release stamp:

```bash
sudo chown -R "$USER:$USER" /opt/pkm
sudo chown -R pkm:pkm /opt/pkm/data
```

### 2. Configuration

```bash
cp deploy/pkm.env.example /opt/pkm/pkm.env
$EDITOR /opt/pkm/pkm.env
```

### 3. systemd unit

```bash
sudo cp deploy/pkm.service /etc/systemd/system/pkm.service
sudo systemctl daemon-reload
sudo systemctl enable pkm
```

The service will not start until the first deploy has created the virtualenv.

### 4. Let the deploy user restart the service

`deploy.sh` calls `sudo systemctl restart pkm`, so grant exactly that:

```bash
echo "$USER ALL=(root) NOPASSWD: /bin/systemctl restart pkm, /bin/systemctl status pkm" \
  | sudo tee /etc/sudoers.d/pkm-deploy
sudo chmod 440 /etc/sudoers.d/pkm-deploy
```

Check the path first — on some images systemctl is `/usr/bin/systemctl`.

### 5. SSH key for CI

On your workstation:

```bash
ssh-keygen -t ed25519 -f pkm-deploy -C "github-actions"
ssh-copy-id -i pkm-deploy.pub <deploy-user>@<pi-host>
ssh-keyscan -p 22 <pi-host>          # value for RPI_KNOWN_HOSTS
```

Keep `pkm-deploy` (the private key) for the repository secret and delete your
local copy afterwards.

## Repository secrets and variables

| Secret            | Example                    | Notes                                     |
| ----------------- | -------------------------- | ----------------------------------------- |
| `RPI_HOST`        | `pi.example.net`           | Hostname or IP reachable from GitHub      |
| `RPI_USER`        | `deploy`                   | The deploy user, not `pkm`                |
| `RPI_SSH_KEY`     | `-----BEGIN OPENSSH...`    | Full private key, including trailing newline |
| `RPI_KNOWN_HOSTS` | `pi.example.net ssh-ed25519 AAAA...` | Output of `ssh-keyscan`; the workflow refuses to run without it |
| `RPI_PORT`        | `22`                       | Optional, defaults to 22                  |

| Variable       | Default    | Notes                                  |
| -------------- | ---------- | -------------------------------------- |
| `RPI_APP_DIR`  | `/opt/pkm` | Must match the paths in `pkm.service`  |

GitHub's hosted runners need to reach the Pi. If it sits behind NAT with no
port forward, either expose it through a tunnel or switch to a self-hosted
runner on the Pi itself.

## Deploying

Pushes to `main` run CI and then deploy. `workflow_dispatch` deploys on demand.
The `production` environment is a natural place to add required reviewers.

## Deploying by hand

```bash
python -m build --wheel
scp dist/*.whl deploy/deploy.sh <deploy-user>@<pi-host>:~/pkm-deploy/
ssh <deploy-user>@<pi-host> \
  "APP_DIR=/opt/pkm bash ~/pkm-deploy/deploy.sh ~/pkm-deploy/pkm-0.1.0-py3-none-any.whl manual"
```

## Verifying and troubleshooting

```bash
curl -s http://127.0.0.1:8000/health      # {"status":"ok","release":"<sha>","notes":0}
sudo systemctl status pkm
journalctl -u pkm -n 100 --no-pager
```

`release` in the health response is the commit that is actually running, which
is the quickest way to confirm a deploy landed.

The five most recent wheels are kept in `/opt/pkm/wheels`. To go back further
than the automatic rollback:

```bash
APP_DIR=/opt/pkm bash ~/pkm-deploy/deploy.sh /opt/pkm/wheels/<older>.whl manual-rollback
```

## Backups

The database is a single SQLite file. Back it up without stopping the service:

```bash
sudo -u pkm sqlite3 /opt/pkm/data/pkm.db ".backup '/opt/pkm/data/backup.db'"
```

Copying the file directly is not safe while the service is running, because
WAL mode keeps recent writes in `pkm.db-wal`.
