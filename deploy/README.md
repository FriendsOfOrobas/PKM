# Wdrożenie na Raspberry Pi

CI buduje tarball katalogu `pms-backend/`, wysyła go na Pi przez SSH,
rozpakowuje jako nowe wydanie, instaluje zależności do współdzielonego
virtualenva i restartuje usługę systemd. Jeśli nowe wydanie nie przejdzie
health checku, skrypt przestawia symlink z powrotem - Pi dalej serwuje
ostatnią działającą wersję, zamiast nic.

Wszystko jest czysto pythonowe, więc Pi nie potrzebuje kompilatora.

## Układ katalogów na Pi

```text
/opt/pms/
  releases/<sha>/    kolejne wydania (trzymane ostatnie 5)
  current -> releases/<sha>
  venv/              współdzielony virtualenv
  data/pms.db        kolejka i locki
  pms.env            konfiguracja operatora
  release.env        stempel wydania, pisany przy każdym deployu
```

## Jednorazowa konfiguracja Pi

### 1. Konto usługi i katalogi

```bash
sudo useradd --system --home /opt/pms --shell /usr/sbin/nologin pms
sudo mkdir -p /opt/pms/data
sudo apt install -y python3-venv curl
```

Wybierz użytkownika deployowego (na to konto loguje się CI). Musi być
właścicielem `/opt/pms`, żeby móc zapisać virtualenv i wydania:

```bash
sudo chown -R "$USER:$USER" /opt/pms
sudo chown -R pms:pms /opt/pms/data
```

### 2. Konfiguracja

```bash
sudo cp deploy/pms.env.example /opt/pms/pms.env
sudo $EDITOR /opt/pms/pms.env      # sekrety kanałów, ścieżka Vaulta
sudo chown pms:pms /opt/pms/pms.env
sudo chmod 640 /opt/pms/pms.env    # są tu sekrety
```

### 3. Unit systemd

```bash
sudo cp deploy/pms.service /etc/systemd/system/pms.service
sudo systemctl daemon-reload
sudo systemctl enable pms
```

Usługa nie wstanie, dopóki pierwszy deploy nie utworzy `current` i venva.

### 4. Pozwolenie na restart dla użytkownika deployowego

`deploy.sh` woła `sudo systemctl restart pms`, więc nadaj dokładnie tyle:

```bash
echo "$USER ALL=(root) NOPASSWD: /bin/systemctl restart pms, /bin/systemctl status pms" \
  | sudo tee /etc/sudoers.d/pms-deploy
sudo chmod 440 /etc/sudoers.d/pms-deploy
```

Sprawdź najpierw ścieżkę - na części obrazów to `/usr/bin/systemctl`.

### 5. Klucz SSH dla CI

Na swojej maszynie:

```bash
ssh-keygen -t ed25519 -f pms-deploy -C "github-actions"
ssh-copy-id -i pms-deploy.pub <uzytkownik-deploya>@<host-pi>
ssh-keyscan -p 22 <host-pi>          # wartość do RPI_KNOWN_HOSTS
```

## Sekrety i zmienne repozytorium

Najszybciej przez `gh` z katalogu repo:

```bash
gh secret set RPI_SSH_KEY     < pms-deploy
gh secret set RPI_KNOWN_HOSTS --body "$(ssh-keyscan -p 22 <host-pi> 2>/dev/null)"
gh secret set RPI_HOST        --body "<host-pi>"
gh secret set RPI_USER        --body "<uzytkownik-deploya>"
gh variable set RPI_APP_DIR   --body "/opt/pms"
```

Klucz prywatny idzie przez `<`, a nie `--body`, żeby nie trafił do historii
powłoki.

| Sekret            | Uwagi                                                   |
| ----------------- | ------------------------------------------------------- |
| `RPI_HOST`        | Host osiągalny z runnerów GitHuba                       |
| `RPI_USER`        | Użytkownik deployowy, nie `pms`                         |
| `RPI_SSH_KEY`     | Cały klucz prywatny, ze znakiem nowej linii na końcu    |
| `RPI_KNOWN_HOSTS` | Wynik `ssh-keyscan`; bez tego workflow się nie uruchomi |
| `RPI_PORT`        | Opcjonalny, domyślnie 22                                |

Runnery GitHuba muszą dosięgnąć Pi. Jeśli Pi siedzi za NAT-em bez
przekierowania portu, wystaw je tunelem albo przełącz się na self-hosted
runnera na samym Pi.

## Deploy

Push na `main` odpala CI, a po nim deploy. `workflow_dispatch` wdraża na
żądanie. Środowisko `production` to naturalne miejsce na wymóg zatwierdzenia.

**Sekrety ustaw zanim utworzysz gałąź `main`** - inaczej pierwszy deploy
wystartuje bez nich i przewróci się na kroku SSH.

## Ręczne wdrożenie

```bash
tar --exclude='.venv' --exclude='__pycache__' --exclude='data' \
    -czf pms-backend.tar.gz -C pms-backend .
scp pms-backend.tar.gz deploy/deploy.sh <uzytkownik>@<host-pi>:~/pms-deploy/
ssh <uzytkownik>@<host-pi> \
  "APP_DIR=/opt/pms bash ~/pms-deploy/deploy.sh ~/pms-deploy/pms-backend.tar.gz reczne"
```

## Weryfikacja i diagnostyka

```bash
curl -s http://127.0.0.1:8000/health   # {"status":"ok","release":"<sha>",...}
sudo systemctl status pms
journalctl -u pms -n 100 --no-pager
```

`release` w odpowiedzi `/health` to commit, który faktycznie działa - to
najszybszy sposób potwierdzenia, że deploy wszedł.

Cofnięcie na starsze wydanie niż to, które wybiera automat:

```bash
ls /opt/pms/releases
sudo ln -sfn /opt/pms/releases/<starszy-sha> /opt/pms/current
sudo systemctl restart pms
```

## Kopie zapasowe

Kolejka to pojedynczy plik SQLite. Kopiuj bez zatrzymywania usługi:

```bash
sudo -u pms sqlite3 /opt/pms/data/pms.db ".backup '/opt/pms/data/backup.db'"
```

Zwykłe skopiowanie pliku przy działającej usłudze nie jest bezpieczne, bo w
trybie WAL świeże zapisy siedzą w `pms.db-wal`.

Sam Vault jest wersjonowany Gitem (Krok 7 roadmapy), więc notatki mają
osobną, ważniejszą kopię zapasową niż ta baza.
