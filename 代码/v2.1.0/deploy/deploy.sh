#!/usr/bin/env bash
# 云服务器一键部署脚本（Ubuntu / Debian / Alibaba Cloud Linux / CentOS 均可）
# 用法：在仓库根目录执行  bash deploy/deploy.sh
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT="$(pwd)"
echo "== 项目目录：$ROOT"

# ---------- 1. 检查 Docker ----------
if ! command -v docker >/dev/null 2>&1; then
  echo "== 未检测到 Docker"
  read -r -p "现在自动安装 Docker？[y/N] " answer
  if [[ "${answer:-N}" =~ ^[Yy]$ ]]; then
    if command -v apt-get >/dev/null 2>&1; then
      curl -fsSL https://get.docker.com | sh
    elif command -v dnf >/dev/null 2>&1; then
      dnf install -y docker-ce docker-ce-cli containerd.io || curl -fsSL https://get.docker.com | sh
    elif command -v yum >/dev/null 2>&1; then
      yum install -y docker || curl -fsSL https://get.docker.com | sh
    else
      echo "!! 无法识别包管理器，请手动安装 Docker 后重试"; exit 1
    fi
    systemctl enable --now docker
  else
    echo "!! 已取消，请先安装 Docker"; exit 1
  fi
fi

if ! docker compose version >/dev/null 2>&1; then
  echo "!! 缺少 docker compose 插件，正在安装"
  if command -v apt-get >/dev/null 2>&1; then
    apt-get update && apt-get install -y docker-compose-plugin
  else
    yum install -y docker-compose-plugin || dnf install -y docker-compose-plugin
  fi
fi

# ---------- 2. 准备环境变量 ----------
cd "$ROOT/deploy"
if [[ ! -f .env ]]; then
  cp .env.example .env
  echo "== 已生成 deploy/.env（AI 接口留空也能正常玩，后续想开 AI 再填）"
fi
mkdir -p data

# ---------- 3. 构建并启动 ----------
echo "== 构建镜像并启动容器"
docker compose up -d --build

sleep 3
if curl -fsS http://127.0.0.1:8000/api/meta >/dev/null; then
  echo "== 服务已启动"
else
  echo "!! 健康检查失败，查看日志：docker compose logs -f"
  exit 1
fi

# ---------- 4. 打印访问方式 ----------
PUBLIC_IP="$(curl -fsS --max-time 5 https://api.ipify.org 2>/dev/null || echo '你的服务器公网IP')"
cat <<EOF

========================================
 电脑访问：http://$PUBLIC_IP:8000
 手机访问：http://$PUBLIC_IP:8000   （同一网络或任意网络都可以）
 API 文档：http://$PUBLIC_IP:8000/docs
========================================

如果打不开，先确认云服务器安全组放行了 TCP 8000（或 80）。

常用命令：
  docker compose logs -f        查看日志
  docker compose restart        重启
  docker compose down           停止
  docker compose up -d --build  改代码后重新部署
EOF