#!/usr/bin/env bash
set -euo pipefail

# ─────────────────────────────────────────────────────────────────────────────
# Financial Advisor — Secure RAG  |  startup script
# ─────────────────────────────────────────────────────────────────────────────

# ── Colours ──────────────────────────────────────────────────────────────────
RESET="\033[0m"
BOLD="\033[1m"
GREEN="\033[0;32m"
YELLOW="\033[0;33m"
RED="\033[0;31m"
CYAN="\033[0;36m"

info()    { echo -e "${CYAN}${BOLD}$1${RESET}"; }
success() { echo -e "${GREEN}${BOLD}$1${RESET}"; }
warn()    { echo -e "${YELLOW}${BOLD}$1${RESET}"; }
error()   { echo -e "${RED}${BOLD}$1${RESET}" >&2; }

# ── Banner ────────────────────────────────────────────────────────────────────
echo -e ""
echo -e "${BOLD}╔══════════════════════════════════════════╗${RESET}"
echo -e "${BOLD}║   💼  Financial Advisor — Secure RAG     ║${RESET}"
echo -e "${BOLD}╚══════════════════════════════════════════╝${RESET}"
echo -e ""

# ── Resolve project root (script's own directory) ─────────────────────────────
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FRONTEND_DIR="$ROOT/frontend"

# ─────────────────────────────────────────────────────────────────────────────
# 1. PREREQUISITE CHECKS
# ─────────────────────────────────────────────────────────────────────────────
info "🔍 Checking prerequisites..."

MISSING=0

check_cmd() {
  local cmd="$1"
  local install_hint="$2"
  if ! command -v "$cmd" &>/dev/null; then
    error "   ✗ '$cmd' not found. $install_hint"
    MISSING=1
  else
    echo -e "   ${GREEN}✓${RESET} $cmd ($(command -v "$cmd"))"
  fi
}

check_cmd "docker"  "Install Docker Desktop from https://www.docker.com/products/docker-desktop"
check_cmd "npm"     "Install Node.js from https://nodejs.org"
check_cmd "ollama"  "Install Ollama from https://ollama.com"

if [[ $MISSING -eq 1 ]]; then
  echo ""
  error "❌ One or more prerequisites are missing. Please install them and re-run this script."
  exit 1
fi

# Verify Docker daemon is actually running (not just installed)
if ! docker info &>/dev/null; then
  echo ""
  error "❌ Docker is installed but the daemon isn't running."
  error "   Please open Docker Desktop and wait for it to start, then re-run."
  exit 1
fi

success "✅ All prerequisites satisfied."
echo ""

# ─────────────────────────────────────────────────────────────────────────────
# 2. ENVIRONMENT SETUP
# ─────────────────────────────────────────────────────────────────────────────
info "⚙️  Checking environment..."

if [[ ! -f "$ROOT/.env" ]]; then
  if [[ -f "$ROOT/.env.example" ]]; then
    cp "$ROOT/.env.example" "$ROOT/.env"
    warn "⚠️  No .env file found — copied from .env.example."
    warn "   👉 Open .env and update your credentials before using the app."
  else
    error "❌ Neither .env nor .env.example found in project root. Cannot continue."
    exit 1
  fi
else
  echo -e "   ${GREEN}✓${RESET} .env file found."
fi

echo ""

# ─────────────────────────────────────────────────────────────────────────────
# 3. OLLAMA
# ─────────────────────────────────────────────────────────────────────────────
info "🤖 Checking Ollama..."

if curl -sf http://localhost:11434/api/tags &>/dev/null; then
  echo -e "   ${GREEN}✓${RESET} Ollama is already running."
else
  warn "   Ollama is not running — starting it in the background..."
  ollama serve &>/dev/null &
  OLLAMA_PID=$!

  # Wait up to 10 s for it to become responsive
  for i in $(seq 1 10); do
    if curl -sf http://localhost:11434/api/tags &>/dev/null; then
      echo -e "   ${GREEN}✓${RESET} Ollama started (pid $OLLAMA_PID)."
      break
    fi
    if [[ $i -eq 10 ]]; then
      error "❌ Ollama did not start within 10 seconds. Check 'ollama serve' manually."
      exit 1
    fi
    sleep 1
  done
fi

echo ""

# ─────────────────────────────────────────────────────────────────────────────
# 4. DOCKER — DATABASE + BACKEND
# ─────────────────────────────────────────────────────────────────────────────
info "🐳 Starting Docker containers (db + backend)..."

cd "$ROOT"
docker compose up -d --build db backend

# Wait for backend health
echo -e "   Waiting for backend to become ready..."
for i in $(seq 1 30); do
  if curl -sf http://localhost:8000/health &>/dev/null; then
    success "   ✅ Backend is up at http://localhost:8000"
    break
  fi
  if [[ $i -eq 30 ]]; then
    warn "   ⚠️  Backend health check timed out — it may still be starting."
    warn "      Run 'docker logs fin_advisor_backend' to inspect."
  fi
  sleep 2
done

echo ""

# ─────────────────────────────────────────────────────────────────────────────
# 5. FRONTEND — DEPENDENCIES
# ─────────────────────────────────────────────────────────────────────────────
info "📦 Checking frontend dependencies..."

cd "$FRONTEND_DIR"

if [[ ! -d "node_modules" ]]; then
  warn "   node_modules not found — running npm install..."
  npm install
  success "   ✅ Dependencies installed."
else
  echo -e "   ${GREEN}✓${RESET} node_modules already present."
fi

echo ""

# ─────────────────────────────────────────────────────────────────────────────
# 6. FRONTEND — DEV SERVER
# ─────────────────────────────────────────────────────────────────────────────
info "🚀 Starting frontend dev server..."
echo ""
echo -e "${BOLD}  Everything is running:${RESET}"
echo -e "  ${GREEN}➜${RESET}  Frontend   ${CYAN}http://localhost:3000${RESET}"
echo -e "  ${GREEN}➜${RESET}  Backend    ${CYAN}http://localhost:8000${RESET}"
echo -e "  ${GREEN}➜${RESET}  API docs   ${CYAN}http://localhost:8000/docs${RESET}"
echo ""
echo -e "  Press ${BOLD}Ctrl+C${RESET} to stop the frontend (Docker containers keep running)."
echo -e "  To stop everything: ${BOLD}docker compose down${RESET}"
echo ""

# Run Vite in the foreground so Ctrl+C cleanly stops it
npm run dev
