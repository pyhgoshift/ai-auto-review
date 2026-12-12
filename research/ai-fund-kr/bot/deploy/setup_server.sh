#!/usr/bin/env bash
# Ubuntu 22.04/24.04 VPS 초기 설정 (root로 1회 실행). 실행 전에 내용을 읽어 볼 것.
set -euo pipefail
timedatectl set-timezone Asia/Seoul
apt-get update && apt-get install -y python3-venv python3-pip git
id kquant >/dev/null 2>&1 || useradd --system --create-home --home-dir /opt/kquant kquant
cp -r ./* /opt/kquant/ && chown -R kquant:kquant /opt/kquant
sudo -u kquant python3 -m venv /opt/kquant/.venv
sudo -u kquant /opt/kquant/.venv/bin/pip install -r /opt/kquant/requirements.txt
echo "다음: /opt/kquant/.env 와 /opt/kquant/config.yaml 을 작성하고 chmod 600 .env 후"
echo "      cp /opt/kquant/deploy/kquant.service /etc/systemd/system/ && systemctl daemon-reload && systemctl enable --now kquant"
