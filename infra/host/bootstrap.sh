#!/bin/sh
# Prepares a fresh Ubuntu 24.04 or Debian 13 server, once, as root:
#
#   curl -fsSL https://raw.githubusercontent.com/<owner>/<repo>/main/infra/host/bootstrap.sh -o bootstrap.sh
#   less bootstrap.sh            # read it first
#   sh bootstrap.sh "ssh-ed25519 AAAA... deploy-key"
#
# The argument is the public half of the key the deploy job signs in with. Afterwards only key
# logins work, as the user "deploy"; add your own key to that user before logging out.
set -eu
deploy_key="${1:?usage: bootstrap.sh '<public SSH key of the deploy job>'}"

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get upgrade --yes
apt-get install --yes ca-certificates curl gnupg ufw fail2ban unattended-upgrades openssl

# Security updates install themselves; the server restarts at 04:00 when one needs it.
cat > /etc/apt/apt.conf.d/52app-upgrades <<'CONF'
Unattended-Upgrade::Automatic-Reboot "true";
Unattended-Upgrade::Automatic-Reboot-Time "04:00";
CONF
systemctl enable --now unattended-upgrades

# Docker from Docker's own repository (the distribution's is older).
. /etc/os-release
install -m 0755 -d /etc/apt/keyrings
curl -fsSL "https://download.docker.com/linux/$ID/gpg" -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/$ID $VERSION_CODENAME stable" \
  > /etc/apt/sources.list.d/docker.list
apt-get update
apt-get install --yes docker-ce docker-ce-cli containerd.io docker-compose-plugin

# Only SSH and the web. Docker's published ports bypass ufw, which is why only Caddy publishes.
ufw default deny incoming
ufw default allow outgoing
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw allow 443/udp
ufw --force enable
systemctl enable --now fail2ban

# The user the deploy job signs in as. Being in the docker group makes it as powerful as root, so
# its key belongs only in the repository's production environment secrets.
id deploy > /dev/null 2>&1 || useradd --create-home --shell /bin/bash --groups docker deploy
install -d -m 700 -o deploy -g deploy /home/deploy/.ssh
echo "$deploy_key" > /home/deploy/.ssh/authorized_keys
chown deploy:deploy /home/deploy/.ssh/authorized_keys
chmod 600 /home/deploy/.ssh/authorized_keys

cat > /etc/ssh/sshd_config.d/50-app.conf <<'CONF'
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
CONF
systemctl reload ssh 2>/dev/null || systemctl reload sshd

install -d -m 750 -o deploy -g deploy /srv/app /srv/app/maintenance /srv/app/dumps

# Nightly backups at 03:30 UTC (infra/host/backup.sh, copied by the first deploy).
cat > /etc/systemd/system/app-backup.service <<'UNIT'
[Unit]
Description=Back up the app's database and files
After=docker.service

[Service]
Type=oneshot
User=deploy
ExecStart=/bin/sh /srv/app/backup.sh
UNIT
cat > /etc/systemd/system/app-backup.timer <<'UNIT'
[Unit]
Description=Back up the app every night

[Timer]
OnCalendar=*-*-* 03:30:00 UTC
Persistent=true
RandomizedDelaySec=10m

[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable app-backup.timer

echo
echo "Done. Next: put .env, app.env, postgres.env, migrate.env and backup.env into /srv/app"
echo "(templates in infra/compose), then run the Release workflow. See docs/DEPLOYMENT_GUIDE.md."
