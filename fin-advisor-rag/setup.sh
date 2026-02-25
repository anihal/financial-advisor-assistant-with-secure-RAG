#!/usr/bin/env bash
# =============================================================================
#  FinAdvisor RAG — Dependency checker & installer
#  Works on macOS (Apple Silicon & Intel).
#  Run from anywhere; the script locates itself.
# =============================================================================

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ERRORS=0
WARNINGS=0

# ── Colours ───────────────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
BLUE='\033[0;34m'; CYAN='\033[0;36m'; BOLD='\033[1m'; NC='\033[0m'

ok()     { echo -e "  ${GREEN}✓${NC}  $1"; }
warn()   { echo -e "  ${YELLOW}⚠${NC}  $1"; WARNINGS=$((WARNINGS + 1)); }
fail()   { echo -e "  ${RED}✗${NC}  $1"; ERRORS=$((ERRORS + 1)); }
info()   { echo -e "  ${CYAN}→${NC}  $1"; }
header() { echo -e "\n${BOLD}${BLUE}━━━  $1  ━━━${NC}"; }
step()   { echo -e "\n  ${BOLD}$1${NC}"; }

# ── Ensure Homebrew is on PATH (Apple Silicon installs to /opt/homebrew) ──────
if [[ -x /opt/homebrew/bin/brew ]]; then
  eval "$(/opt/homebrew/bin/brew shellenv)"
fi

# =============================================================================
#  1. HOMEBREW
# =============================================================================
header "Homebrew"

if command -v brew &>/dev/null; then
  ok "Homebrew $(brew --version | head -1 | awk '{print $2}')"
else
  step "Installing Homebrew…"
  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
  # Re-evaluate PATH after install
  if [[ -x /opt/homebrew/bin/brew ]]; then
    eval "$(/opt/homebrew/bin/brew shellenv)"
    ok "Homebrew installed"
  elif [[ -x /usr/local/bin/brew ]]; then
    ok "Homebrew installed (Intel)"
  else
    fail "Homebrew install failed — visit https://brew.sh and install manually"
  fi
fi

# =============================================================================
#  2. DOCKER
# =============================================================================
header "Docker"

DOCKER_BIN=""
for candidate in \
    "$(command -v docker 2>/dev/null)" \
    /usr/local/bin/docker \
    /opt/homebrew/bin/docker \
    "$HOME/.docker/bin/docker"; do
  if [[ -x "$candidate" ]]; then
    DOCKER_BIN="$candidate"
    break
  fi
done

if [[ -n "$DOCKER_BIN" ]]; then
  ok "Docker CLI found at $DOCKER_BIN ($("$DOCKER_BIN" --version 2>/dev/null | head -1))"
else
  step "Docker not found — installing Docker Desktop via Homebrew…"
  if brew install --cask docker 2>&1; then
    ok "Docker Desktop installed"
    # Locate the binary Docker Desktop places
    for candidate in \
        /Applications/Docker.app/Contents/Resources/bin/docker \
        /usr/local/bin/docker \
        "$HOME/.docker/bin/docker"; do
      if [[ -x "$candidate" ]]; then
        DOCKER_BIN="$candidate"
        break
      fi
    done
  else
    fail "Docker Desktop installation failed — install manually from https://docs.docker.com/desktop/mac/install/"
  fi
fi

# Check if the Docker daemon is reachable
step "Checking Docker daemon…"
if docker info &>/dev/null 2>&1; then
  ok "Docker daemon is running"
else
  # Try launching Docker Desktop
  if [[ -d /Applications/Docker.app ]]; then
    info "Launching Docker Desktop…"
    open -a Docker

    echo -n "  Waiting for daemon"
    WAITED=0
    until docker info &>/dev/null 2>&1; do
      echo -n "."
      sleep 3
      WAITED=$((WAITED + 3))
      if [[ $WAITED -ge 90 ]]; then
        echo ""
        fail "Docker daemon did not start within 90 s."
        info "Open Docker Desktop manually, accept the licence agreement, then re-run this script."
        break
      fi
    done

    if docker info &>/dev/null 2>&1; then
      echo ""
      ok "Docker daemon is running"
    fi
  else
    fail "Docker Desktop not found at /Applications/Docker.app"
    info "Install from https://docs.docker.com/desktop/mac/install/ then re-run"
  fi
fi

# =============================================================================
#  3. NODE.JS & NPM
# =============================================================================
header "Node.js & npm"

if command -v node &>/dev/null; then
  NODE_VER=$(node --version)
  NODE_MAJOR=$(echo "$NODE_VER" | tr -d 'v' | cut -d. -f1)
  if [[ $NODE_MAJOR -ge 18 ]]; then
    ok "Node.js $NODE_VER"
  else
    warn "Node.js $NODE_VER is below the required v18 — upgrading…"
    brew upgrade node || brew install node@20
  fi
else
  step "Node.js not found — installing via Homebrew…"
  brew install node@20
  ok "Node.js installed"
fi

if command -v npm &>/dev/null; then
  ok "npm $(npm --version)"
else
  fail "npm not found (should ship with Node.js)"
fi

# =============================================================================
#  4. PYTHON
# =============================================================================
header "Python 3"

if command -v python3 &>/dev/null; then
  ok "$(python3 --version)"
else
  step "Python 3 not found — installing via Homebrew…"
  brew install python3
  ok "Python 3 installed"
fi

# =============================================================================
#  5. OLLAMA
# =============================================================================
header "Ollama"

if ! command -v ollama &>/dev/null; then
  fail "Ollama CLI not found"
  info "Install the Mac app from https://ollama.com and rerun this script"
  ERRORS=$((ERRORS + 1))
else
  ok "Ollama CLI $(ollama --version 2>/dev/null | head -1)"

  # Check daemon
  if curl -sf http://localhost:11434/api/tags &>/dev/null; then
    ok "Ollama daemon is running"
  else
    info "Starting Ollama…"
    open -a Ollama 2>/dev/null || true
    sleep 4
    if curl -sf http://localhost:11434/api/tags &>/dev/null; then
      ok "Ollama daemon started"
    else
      warn "Ollama daemon not reachable — start the Ollama app and rerun if model pulls fail"
    fi
  fi

  # Models
  step "Checking models…"
  INSTALLED_MODELS=$(curl -sf http://localhost:11434/api/tags 2>/dev/null \
    | python3 -c "import sys,json; [print(m['name']) for m in json.load(sys.stdin).get('models',[])]" \
    2>/dev/null || echo "")

  # Chat model
  if echo "$INSTALLED_MODELS" | grep -q "gpt-oss:20b"; then
    ok "gpt-oss:20b  (chat)"
  else
    warn "gpt-oss:20b not found"
    info "Run:  ollama pull gpt-oss:20b"
  fi

  # Embedding model
  if echo "$INSTALLED_MODELS" | grep -q "nomic-embed-text"; then
    ok "nomic-embed-text  (embeddings)"
  else
    step "Pulling nomic-embed-text (~270 MB)…"
    if ollama pull nomic-embed-text; then
      ok "nomic-embed-text pulled"
    else
      fail "Failed to pull nomic-embed-text"
      info "Run manually:  ollama pull nomic-embed-text"
    fi
  fi
fi

# =============================================================================
#  6. ENVIRONMENT FILE
# =============================================================================
header ".env"

ENV_FILE="$SCRIPT_DIR/.env"
ENV_EXAMPLE="$SCRIPT_DIR/.env.example"

if [[ -f "$ENV_FILE" ]]; then
  ok ".env exists"
else
  if [[ -f "$ENV_EXAMPLE" ]]; then
    cp "$ENV_EXAMPLE" "$ENV_FILE"
    ok ".env created from .env.example"
    warn "Review $ENV_FILE and set POSTGRES_PASSWORD and SECRET_KEY before going to production"
  else
    fail ".env.example not found — cannot create .env"
  fi
fi

# =============================================================================
#  7. FRONTEND DEPENDENCIES
# =============================================================================
header "Frontend (npm install)"

FRONTEND_DIR="$SCRIPT_DIR/frontend"

if [[ ! -d "$FRONTEND_DIR" ]]; then
  fail "frontend/ directory not found"
else
  if [[ -d "$FRONTEND_DIR/node_modules" ]]; then
    ok "node_modules already installed"
  else
    step "Running npm install in frontend/…"
    if (cd "$FRONTEND_DIR" && npm install --silent); then
      ok "Frontend dependencies installed"
    else
      fail "npm install failed"
    fi
  fi
fi

# =============================================================================
#  SUMMARY
# =============================================================================
echo ""
echo -e "${BOLD}${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"

if [[ $ERRORS -gt 0 ]]; then
  echo -e "  ${RED}${BOLD}$ERRORS error(s) found — fix them above before running.${NC}"
  echo -e "${BOLD}${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}\n"
  exit 1
fi

if [[ $WARNINGS -gt 0 ]]; then
  echo -e "  ${YELLOW}${BOLD}$WARNINGS warning(s) — see above.${NC}"
fi

echo -e "  ${GREEN}${BOLD}All dependencies satisfied. Ready to launch!${NC}"
echo -e "${BOLD}${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"

cat <<'RUN'

  ┌─────────────────────────────────────────────────────────┐
  │  HOW TO RUN                                             │
  ├─────────────────────────────────────────────────────────┤
  │                                                         │
  │  Terminal 1 — Database + Backend                        │
  │  ─────────────────────────────────────────────────────  │
  │  docker compose up db backend --build                   │
  │                                                         │
  │  Terminal 2 — Migrations (first run only)               │
  │  ─────────────────────────────────────────────────────  │
  │  docker exec fin_advisor_backend alembic upgrade head   │
  │                                                         │
  │  Terminal 3 — Frontend                                  │
  │  ─────────────────────────────────────────────────────  │
  │  cd frontend && npm run dev                             │
  │                                                         │
  │  Then open:  http://localhost:3000                      │
  │  API docs:   http://localhost:8000/docs                 │
  │                                                         │
  └─────────────────────────────────────────────────────────┘

RUN
