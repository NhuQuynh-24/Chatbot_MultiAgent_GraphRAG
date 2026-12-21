#!/usr/bin/env bash
# Cài swap, Docker, Nginx, Certbot trên Ubuntu 24.04. Chạy lại nhiều lần vẫn an toàn.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

sudo apt-get update
sudo -E apt-get upgrade -y
sudo -E apt-get install -y ca-certificates curl git nginx certbot python3-certbot-nginx

if ! sudo swapon --show | grep -q /swapfile; then
  if [ ! -f /swapfile ]; then
    sudo fallocate -l 2G /swapfile
    sudo chmod 600 /swapfile
    sudo mkswap /swapfile
  fi
  sudo swapon /swapfile
fi
grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

if ! command -v docker >/dev/null; then
  sudo install -m 0755 -d /etc/apt/keyrings
  sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  sudo chmod a+r /etc/apt/keyrings/docker.asc
  # shellcheck disable=SC1091
  . /etc/os-release
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${VERSION_CODENAME} stable" \
    | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
  sudo apt-get update
  sudo -E apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi

sudo systemctl enable --now docker nginx
sudo usermod -aG docker "$USER"

echo "XONG. Thoát SSH rồi vào lại để dùng docker không cần sudo."
if [ -f /var/run/reboot-required ]; then
  echo "Server cần khởi động lại. Hãy hỏi chủ dự án trước."
fi
