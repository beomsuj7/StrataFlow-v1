#!/usr/bin/env bash

################################################################################
# KIS Trading Platform - Project Management Script
# Version: 4.1.0 (AI Pipeline + Seed-Data commands added)
################################################################################

set -euo pipefail

# --- Path Setup --------------------------------------------------------------
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="${SCRIPT_DIR}"
VENV_DIR="${PROJECT_ROOT}/.venv"
ENV_FILE="${PROJECT_ROOT}/.env"
ENV_EXAMPLE="${PROJECT_ROOT}/.env.example"

# --- Color Setup -------------------------------------------------------------
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
MAGENTA='\033[0;35m'
BOLD='\033[1m'
DIM='\033[2m'
NC='\033[0m'

# --- Utility Functions -------------------------------------------------------
info()  { echo -e "${GREEN}[INFO]${NC} $*"; }
warn()  { echo -e "${YELLOW}[WARN]${NC} $*"; }
error() { echo -e "${RED}[ERROR]${NC} $*"; exit 1; }
step()  { echo -e "${BLUE}[STEP]${NC} $*"; }
debug() { [[ "${VERBOSE:-0}" == "1" ]] && echo -e "${DIM}[DEBUG] $*${NC}"; }

################################################################################
# Docker Compose Command Detection
################################################################################

DOCKER_COMPOSE_CMD=""

detect_docker_compose() {
    if [[ -n "${DOCKER_COMPOSE_CMD}" ]]; then return 0; fi

    if docker compose version &>/dev/null; then
        DOCKER_COMPOSE_CMD="docker compose"
    elif command -v docker-compose &>/dev/null; then
        DOCKER_COMPOSE_CMD="docker-compose"
    else
        error "Docker Compose를 찾을 수 없습니다."
    fi
}

check_docker() {
    if ! command -v docker &>/dev/null; then
        error "Docker가 설치되지 않았습니다. Docker를 먼저 설치해주세요."
    fi
    if ! docker info &>/dev/null 2>&1; then
        error "Docker 데몬이 실행되지 않고 있습니다. Docker Desktop을 시작해주세요."
    fi
    detect_docker_compose
}

check_python() {
    SYSTEM_PYTHON=""
    for candidate in python3.12 python3.11 python3.10 python3; do
        if command -v "$candidate" &>/dev/null; then
            SYSTEM_PYTHON="$candidate"
            break
        fi
    done
    [[ -z "${SYSTEM_PYTHON}" ]] && error "Python 3.10+ 이 필요합니다."

    local ver_str major minor
    ver_str=$($SYSTEM_PYTHON --version 2>&1 | awk '{print $2}')
    major=$(echo "$ver_str" | cut -d. -f1)
    minor=$(echo "$ver_str" | cut -d. -f2)

    info "감지된 Python: $SYSTEM_PYTHON ($ver_str)"

    if [[ "$major" -lt 3 ]] || { [[ "$major" -eq 3 ]] && [[ "$minor" -lt 10 ]]; }; then
        error "Python 3.10 이상이 필요합니다. (현재: $ver_str)"
    fi
}

################################################################################
# .env Validation
################################################################################

ensure_env() {
    if [[ ! -f "${ENV_FILE}" ]]; then
        if [[ -f "${ENV_EXAMPLE}" ]]; then
            cp "${ENV_EXAMPLE}" "${ENV_FILE}"
            warn ".env 파일이 .env.example에서 복사되었습니다."
            warn "반드시 .env를 열어 실제 값으로 수정하세요!"
        else
            error ".env 파일이 없습니다. .env.example을 .env로 복사 후 설정하세요."
        fi
    fi
}

validate_env() {
    ensure_env
    local missing=()

    # 필수 변수 목록
    local required_vars=(DB_PASSWORD REDIS_PASSWORD)
    for var in "${required_vars[@]}"; do
        if ! grep -qE "^${var}=" "${ENV_FILE}" 2>/dev/null; then
            missing+=("$var")
        fi
    done

    if [[ ${#missing[@]} -gt 0 ]]; then
        warn "다음 필수 환경변수가 .env에 설정되지 않았습니다:"
        for v in "${missing[@]}"; do
            echo "  - $v"
        done
        return 1
    fi
    return 0
}

################################################################################
# Commands
################################################################################

# --- install -----------------------------------------------------------------
cmd_install() {
    step "설치 작업을 시작합니다..."

    check_python
    ensure_env

    # 가상환경 생성 (기존 venv가 있으면 재사용)
    if [[ ! -d "${VENV_DIR}" ]]; then
        info "Python 가상환경을 생성합니다 ($SYSTEM_PYTHON)..."
        ${SYSTEM_PYTHON} -m venv "${VENV_DIR}"
    else
        info "기존 가상환경을 재사용합니다."
    fi

    local PIP="${VENV_DIR}/bin/pip"
    [[ ! -f "$PIP" ]] && PIP="${VENV_DIR}/Scripts/pip"   # Windows fallback

    if [[ -f "${PROJECT_ROOT}/requirements.txt" ]]; then
        info "Python 패키지를 설치합니다..."
        "$PIP" install --upgrade pip -q
        "$PIP" install -r "${PROJECT_ROOT}/requirements.txt" || \
            error "패키지 설치 실패. 위 로그를 확인하세요."
    fi

    # Frontend
    if [[ -d "${PROJECT_ROOT}/frontend" ]] && command -v npm &>/dev/null; then
        info "Frontend 의존성을 설치합니다..."
        (cd "${PROJECT_ROOT}/frontend" && npm install --legacy-peer-deps)
    fi

    echo ""
    info "[OK] 설치가 완료되었습니다!"
    echo "  1. .env 파일에서 API 키와 DB 정보를 확인하세요"
    echo "  2. Docker 시작:       ./project.sh start"
    echo "  3. 인프라만 시작:     ./project.sh infra"
    echo "  4. 상태 확인:         ./project.sh status"
}

# --- start -------------------------------------------------------------------
cmd_start() {
    local services=("$@")
    check_docker
    ensure_env
    cd "${PROJECT_ROOT}"

    if [[ ${#services[@]} -eq 0 ]]; then
        info "모든 서비스를 시작합니다..."
        ${DOCKER_COMPOSE_CMD} up -d
    else
        info "선택 서비스 시작: ${services[*]}"
        ${DOCKER_COMPOSE_CMD} up -d "${services[@]}"
    fi

    echo ""
    info "[OK] 서비스가 시작되었습니다!"
    _print_urls
}

# --- infra (DB + Redis + ES 만 시작) ----------------------------------------
cmd_infra() {
    check_docker
    ensure_env
    cd "${PROJECT_ROOT}"

    info "인프라 서비스만 시작합니다 (db, redis)..."
    ${DOCKER_COMPOSE_CMD} up -d db redis

    echo ""
    info "[OK] 인프라 서비스가 시작되었습니다."
    echo "  PostgreSQL:     localhost:${DB_PORT:-5432}"
    echo "  Redis:          localhost:${REDIS_PORT:-6379}"
    echo ""
    echo "  💡 모니터링 스택(ES/Kibana)이 필요하면: ./project.sh monitoring"
}

# --- stop --------------------------------------------------------------------
cmd_stop() {
    local services=("$@")
    check_docker
    cd "${PROJECT_ROOT}"

    if [[ ${#services[@]} -eq 0 ]]; then
        step "모든 서비스를 중지합니다..."
        ${DOCKER_COMPOSE_CMD} down
    else
        step "선택 서비스 중지: ${services[*]}"
        ${DOCKER_COMPOSE_CMD} stop "${services[@]}"
    fi
    info "서비스가 중지되었습니다."
}

# --- restart -----------------------------------------------------------------
cmd_restart() {
    local services=("$@")
    check_docker
    cd "${PROJECT_ROOT}"

    if [[ ${#services[@]} -eq 0 ]]; then
        step "전체 서비스를 재시작합니다..."
        ${DOCKER_COMPOSE_CMD} restart
    else
        step "선택 서비스 재시작: ${services[*]}"
        ${DOCKER_COMPOSE_CMD} restart "${services[@]}"
    fi
    info "재시작 완료."
}

# --- status ------------------------------------------------------------------
cmd_status() {
    check_docker
    cd "${PROJECT_ROOT}"

    echo ""
    echo -e "${BOLD}==========================================================${NC}"
    echo -e "${BOLD}  KIS Trading Platform -- Service Status${NC}"
    echo -e "${BOLD}==========================================================${NC}"
    echo ""

    # Docker Compose 서비스 상태
    ${DOCKER_COMPOSE_CMD} ps --format "table {{.Name}}\t{{.Status}}\t{{.Ports}}" 2>/dev/null \
        || ${DOCKER_COMPOSE_CMD} ps

    echo ""

    # 간단한 접속 테스트
    _check_endpoint "Backend"    "http://localhost:28001/health"
    _check_endpoint "Crawler"    "http://localhost:28002/health"
    _check_endpoint "TradingBot" "http://localhost:28003/health"
    _check_endpoint "Frontend"   "http://localhost:30001/"
    echo ""
}

_check_endpoint() {
    local name=$1 url=$2
    if curl -sf --max-time 3 "$url" &>/dev/null; then
        echo -e "  ${GREEN}*${NC} ${name} -- ${GREEN}Healthy${NC}  ($url)"
    else
        echo -e "  ${RED}*${NC} ${name} -- ${RED}Unreachable${NC}  ($url)"
    fi
}

# --- logs --------------------------------------------------------------------
cmd_logs() {
    check_docker
    cd "${PROJECT_ROOT}"
    local service="${1:-}"
    local lines="${LOG_LINES:-100}"

    if [[ -n "${service}" ]]; then
        ${DOCKER_COMPOSE_CMD} logs -f --tail="${lines}" "${service}"
    else
        ${DOCKER_COMPOSE_CMD} logs -f --tail="${lines}"
    fi
}

# --- build -------------------------------------------------------------------
cmd_build() {
    local services=("$@")
    check_docker
    cd "${PROJECT_ROOT}"

    if [[ ${#services[@]} -eq 0 ]]; then
        step "이미지 기반 서비스를 pull합니다 (db, redis)..."
        ${DOCKER_COMPOSE_CMD} pull db redis 2>/dev/null || true
        step "전체 Docker 이미지를 빌드합니다..."
        ${DOCKER_COMPOSE_CMD} build
    else
        # 이미지 기반 서비스는 pull, 빌드 기반은 build
        local pull_svcs=()
        local build_svcs=()
        for svc in "${services[@]}"; do
            case "${svc}" in
                db|redis|elasticsearch|kibana|filebeat)
                    pull_svcs+=("${svc}") ;;
                *)
                    build_svcs+=("${svc}") ;;
            esac
        done
        if [[ ${#pull_svcs[@]} -gt 0 ]]; then
            step "이미지 pull: ${pull_svcs[*]}"
            ${DOCKER_COMPOSE_CMD} pull "${pull_svcs[@]}" 2>/dev/null || true
        fi
        if [[ ${#build_svcs[@]} -gt 0 ]]; then
            step "서비스 빌드: ${build_svcs[*]}"
            ${DOCKER_COMPOSE_CMD} build "${build_svcs[@]}"
        fi
    fi
    info "빌드 완료!"
}

# --- rebuild (no-cache build + restart) --------------------------------------
cmd_rebuild() {
    local services=("$@")
    check_docker
    cd "${PROJECT_ROOT}"

    if [[ ${#services[@]} -eq 0 ]]; then
        step "이미지 기반 서비스를 pull합니다 (db, redis)..."
        ${DOCKER_COMPOSE_CMD} pull db redis 2>/dev/null || true
        step "전체 서비스를 --no-cache로 재빌드합니다..."
        ${DOCKER_COMPOSE_CMD} build --no-cache
        ${DOCKER_COMPOSE_CMD} up -d

        # DB 마이그레이션 (볼륨 유지 -> 스키마 업데이트 필요)
        info "DB 마이그레이션을 실행합니다..."
        if _run_alembic upgrade head 2>/dev/null; then
            info "[OK] DB 마이그레이션 완료"
        else
            warn "[WARN]  DB 마이그레이션 실패 -- 수동 실행 필요: ./project.sh db migrate"
        fi
    else
        step "선택 서비스 재빌드: ${services[*]}"
        ${DOCKER_COMPOSE_CMD} build --no-cache "${services[@]}"
        ${DOCKER_COMPOSE_CMD} up -d "${services[@]}"
    fi
    info "재빌드 + 재시작 완료!"
}

# --- exec (컨테이너 쉘 접속) -------------------------------------------------
cmd_exec() {
    local service="${1:-}"
    local shell_cmd="${2:-/bin/bash}"
    check_docker
    cd "${PROJECT_ROOT}"

    if [[ -z "${service}" ]]; then
        echo "사용법: ./project.sh exec <service> [command]"
        echo ""
        echo "서비스 목록: db, redis, elasticsearch, backend, crawler, trading-bot, frontend"
        echo ""
        echo "예제:"
        echo "  ./project.sh exec backend              # bash shell"
        echo "  ./project.sh exec db psql              # PostgreSQL CLI"
        echo "  ./project.sh exec redis redis-cli      # Redis CLI"
        return 1
    fi

    # 특수 명령어 매핑
    case "${service}" in
        db)
            if [[ "$shell_cmd" == "psql" ]]; then
                shell_cmd='psql -U ${POSTGRES_USER:-trading_user} -d ${POSTGRES_DB:-trading_db}'
            fi
            ;;
        redis)
            if [[ "$shell_cmd" == "redis-cli" ]]; then
                shell_cmd='redis-cli -a ${REDIS_PASSWORD}'
            fi
            ;;
    esac

    ${DOCKER_COMPOSE_CMD} exec "${service}" sh -c "${shell_cmd}"
}

# --- db (데이터베이스 관리) --------------------------------------------------
cmd_db() {
    local subcmd="${1:-help}"
    shift 2>/dev/null || true

    case "${subcmd}" in
        migrate)
            step "Alembic 마이그레이션을 실행합니다..."
            _run_alembic upgrade head
            info "마이그레이션 완료!"
            ;;
        revision)
            local msg="${1:-auto_migration}"
            step "새 마이그레이션 리비전을 생성합니다..."
            _run_alembic revision --autogenerate -m "${msg}"
            info "리비전 생성 완료!"
            ;;
        downgrade)
            local target="${1:--1}"
            warn "다운그레이드를 실행합니다 (target: ${target})..."
            _run_alembic downgrade "${target}"
            info "다운그레이드 완료."
            ;;
        history)
            _run_alembic history --verbose
            ;;
        current)
            _run_alembic current
            ;;
        reset)
            warn "[WARN]  DB 볼륨을 삭제하고 재생성합니다. 모든 데이터가 삭제됩니다!"
            echo -n "계속하시겠습니까? [y/N] "
            read -r confirm
            if [[ "${confirm}" =~ ^[Yy]$ ]]; then
                check_docker
                cd "${PROJECT_ROOT}"
                ${DOCKER_COMPOSE_CMD} stop db
                ${DOCKER_COMPOSE_CMD} rm -f db
                docker volume rm "$(basename "${PROJECT_ROOT}" | tr '[:upper:]' '[:lower:]' | tr -cd '[:alnum:]')_postgres_data" 2>/dev/null || true
                ${DOCKER_COMPOSE_CMD} up -d db
                info "DB가 초기화되었습니다. 마이그레이션 실행: ./project.sh db migrate"
            else
                info "취소되었습니다."
            fi
            ;;
        *)
            echo "사용법: ./project.sh db <command>"
            echo ""
            echo "Commands:"
            echo "  migrate           Alembic upgrade head"
            echo "  revision [msg]    새 마이그레이션 생성 (autogenerate)"
            echo "  downgrade [rev]   다운그레이드 (기본: -1)"
            echo "  history           마이그레이션 기록 조회"
            echo "  current           현재 마이그레이션 상태"
            echo "  reset             DB 볼륨 삭제 및 재생성 ([WARN] 데이터 삭제)"
            ;;
    esac
}

_run_python() {
    local py="${VENV_DIR}/bin/python"
    [[ ! -f "$py" ]] && py="${VENV_DIR}/Scripts/python"
    [[ ! -f "$py" ]] && py="python3"
    cd "${PROJECT_ROOT}"
    "$py" "$@"
}

# Run alembic inside the backend Docker container if it's running,
# otherwise fall back to local Python (dev mode).
_run_alembic() {
    if docker inspect trading_backend &>/dev/null 2>&1 \
       && [[ "$(docker inspect -f '{{.State.Running}}' trading_backend 2>/dev/null)" == "true" ]]; then
        docker exec trading_backend python -m alembic "$@"
    else
        _run_python -m alembic "$@"
    fi
}

# --- test --------------------------------------------------------------------
cmd_test() {
    local target="${1:-all}"
    local PYTEST
    PYTEST="${VENV_DIR}/bin/pytest"
    [[ ! -f "$PYTEST" ]] && PYTEST="${VENV_DIR}/Scripts/pytest"
    [[ ! -f "$PYTEST" ]] && error "pytest가 없습니다. './project.sh install'을 먼저 실행하세요."

    cd "${PROJECT_ROOT}"

    case "${target}" in
        all)
            step "전체 테스트 실행..."
            "$PYTEST" backend/tests/ crawler/tests/ tradingbot/tests/ shared/tests/ -v --tb=short
            ;;
        backend)
            step "Backend 테스트 실행..."
            "$PYTEST" backend/tests/ -v --tb=short
            ;;
        crawler)
            step "Crawler 테스트 실행..."
            "$PYTEST" crawler/tests/ -v --tb=short
            ;;
        bot|tradingbot)
            step "TradingBot 테스트 실행..."
            "$PYTEST" tradingbot/tests/ -v --tb=short
            ;;
        shared)
            step "Shared 테스트 실행..."
            "$PYTEST" shared/tests/ -v --tb=short
            ;;
        unit)
            step "Unit 테스트 실행..."
            "$PYTEST" -m unit -v --tb=short
            ;;
        integration)
            step "Integration 테스트 실행..."
            "$PYTEST" -m integration -v --tb=short
            ;;
        *)
            step "커스텀 경로 테스트 실행: ${target}"
            "$PYTEST" "${target}" -v --tb=short
            ;;
    esac
}

# --- clean -------------------------------------------------------------------
cmd_clean() {
    step "정리 작업을 시작합니다..."
    cd "${PROJECT_ROOT}"
    find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
    find . -type f -name "*.pyc" -delete 2>/dev/null || true
    rm -rf .pytest_cache .mypy_cache htmlcov .coverage 2>/dev/null || true
    rm -rf logs/*.log 2>/dev/null || true
    info "정리 완료! (venv은 보존됨)"

    if [[ "${1:-}" == "--all" ]]; then
        warn "가상환경(venv)도 삭제합니다..."
        rm -rf "${VENV_DIR}"
        info "venv 삭제 완료."
    fi
}

# --- deploy ------------------------------------------------------------------
cmd_deploy() {
    step "🚀 프로덕션 배포를 시작합니다... (모니터링 스택 포함)"

    check_docker
    cd "${PROJECT_ROOT}"

    # 1. 사전 검증
    info "Step 1/6: 사전 검증..."
    ensure_env
    if ! validate_env; then
        error ".env 파일의 필수 값이 누락되었습니다. 설정 후 다시 시도하세요."
    fi
    info "[OK] 사전 검증 완료"

    # 2. 설정 백업 (변경된 경우에만)
    info "Step 2/6: 환경 설정 백업 확인..."
    local latest_backup
    latest_backup=$(ls -t "${ENV_FILE}.backup."* 2>/dev/null | head -1) || true
    if [[ -z "$latest_backup" ]] || ! cmp -s "${ENV_FILE}" "$latest_backup"; then
        cp "${ENV_FILE}" "${ENV_FILE}.backup.$(date +%Y%m%d%H%M%S)"
        info "[OK] .env 변경 감지 → 백업 완료"
    else
        info "[OK] .env 변경 없음 → 백업 생략"
    fi

    # 3. 기존 컨테이너 중지 ([WARN] 볼륨은 보존! 데이터 보호)
    info "Step 3/6: 기존 컨테이너 중지 (볼륨 보존)..."
    ${DOCKER_COMPOSE_CMD} --profile monitoring down --timeout 30 || true

    # 프로젝트 이미지만 삭제 (base image는 유지)
    local images
    images=$(docker images --format "{{.Repository}}:{{.Tag}}" | grep -iE "pystest23123|trading" || true)
    if [[ -n "${images}" ]]; then
        echo "$images" | xargs -r docker rmi -f 2>/dev/null || true
    fi
    docker system prune -f 2>/dev/null || true
    info "[OK] 정리 완료 (데이터 볼륨 보존됨)"

    # 4. 이미지 pull + 전체 서비스 재빌드
    info "Step 4/6: 모든 서비스를 새로 빌드합니다... (5-15분 소요)"
    ${DOCKER_COMPOSE_CMD} --profile monitoring pull db redis elasticsearch kibana 2>/dev/null || true
    if ! ${DOCKER_COMPOSE_CMD} --profile monitoring build --no-cache --pull; then
        error "빌드 실패! 에러 로그를 확인하세요."
    fi
    info "[OK] 빌드 완료"

    # 5. 서비스 시작 + 헬스 체크
    info "Step 5/6: 서비스 시작 및 검증 (모니터링 포함)..."
    if ! ${DOCKER_COMPOSE_CMD} --profile monitoring up -d; then
        error "서비스 시작 실패!"
    fi

    _wait_healthy 180

    # 6. DB 마이그레이션 (볼륨이 유지되므로 스키마 업데이트 필요)
    info "Step 6/6: DB 마이그레이션 실행 (alembic upgrade head)..."
    if _run_alembic upgrade head 2>/dev/null; then
        info "[OK] DB 마이그레이션 완료"
    else
        warn "[WARN] DB 마이그레이션 실패 -- 수동 실행 필요: ./project.sh db migrate"
    fi

    echo ""
    echo -e "${BOLD}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${GREEN}${BOLD}🎉 배포 완료!${NC}"
    echo -e "${BOLD}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    _print_urls
    echo ""
    echo "� 기본 계정 (자동 시딩):"
    echo "  admin  / admin123   (관리자)"
    echo "  trader / trader123  (트레이더)"
    echo "  viewer / viewer123  (뷰어)"
    echo ""
    echo "�📊 컨테이너 상태:"
    docker ps --format "table {{.Names}}\t{{.Status}}" | sort
    echo ""

    # 오래된 백업 정리 (7일 이상)
    find "${PROJECT_ROOT}" -maxdepth 1 -name ".env.backup.*" -mtime +7 -delete 2>/dev/null || true
}

# --- dev (로컬 개발 모드) ----------------------------------------------------
cmd_dev() {
    local target="${1:-backend}"

    check_docker
    ensure_env
    cd "${PROJECT_ROOT}"

    # 인프라가 없으면 자동 시작
    local db_running
    db_running=$(${DOCKER_COMPOSE_CMD} ps -q db 2>/dev/null || true)
    if [[ -z "${db_running}" ]]; then
        info "인프라 서비스를 먼저 시작합니다..."
        ${DOCKER_COMPOSE_CMD} up -d db redis
        info "인프라 준비 대기 중..."
        _wait_healthy 60 || true
    fi

    case "${target}" in
        backend)
            info "Backend 개발 서버를 시작합니다 (auto-reload)..."
            _run_python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
            ;;
        crawler)
            info "Crawler를 로컬에서 실행합니다..."
            _run_python crawler/main.py
            ;;
        bot|tradingbot)
            info "TradingBot을 로컬에서 실행합니다..."
            _run_python tradingbot/main.py
            ;;
        frontend)
            info "Frontend 개발 서버를 시작합니다..."
            (cd frontend && npm run dev)
            ;;
        *)
            echo "사용법: ./project.sh dev <backend|crawler|bot|frontend>"
            ;;
    esac
}

# --- pull (이미지 업데이트) --------------------------------------------------
cmd_pull() {
    check_docker
    cd "${PROJECT_ROOT}"
    step "최신 베이스 이미지를 가져옵니다..."
    ${DOCKER_COMPOSE_CMD} pull
    info "이미지 업데이트 완료!"
}

# --- monitoring (ES + Kibana + Log-collector) --------------------------------
cmd_monitoring() {
    check_docker
    ensure_env
    cd "${PROJECT_ROOT}"

    local subcmd="${1:-start}"
    case "${subcmd}" in
        start|up)
            info "모니터링 스택을 시작합니다 (Elasticsearch, Kibana, Filebeat)..."
            ${DOCKER_COMPOSE_CMD} --profile monitoring up -d
            echo ""
            info "[OK] 모니터링 서비스가 시작되었습니다."
            echo "  Elasticsearch:  http://localhost:${ES_PORT:-9200}"
            echo "  Kibana:         http://localhost:15601"
            ;;
        stop)
            info "모니터링 스택을 중지합니다..."
            ${DOCKER_COMPOSE_CMD} --profile monitoring stop elasticsearch kibana filebeat 2>/dev/null || true
            info "모니터링 서비스가 중지되었습니다."
            ;;
        *)
            echo "사용법: ./project.sh monitoring [start|stop]"
            ;;
    esac
}

# --- health (헬스 체크) ------------------------------------------------------
cmd_health() {
    check_docker
    cd "${PROJECT_ROOT}"
    _wait_healthy "${1:-60}"
}

# --- down (볼륨 포함 완전 중지) ----------------------------------------------
cmd_down() {
    check_docker
    cd "${PROJECT_ROOT}"

    if [[ "${1:-}" == "--volumes" ]] || [[ "${1:-}" == "-v" ]]; then
        warn "[WARN]  모든 컨테이너와 볼륨(DB 데이터 포함)을 삭제합니다!"
        echo -n "계속하시겠습니까? [y/N] "
        read -r confirm
        if [[ "${confirm}" =~ ^[Yy]$ ]]; then
            ${DOCKER_COMPOSE_CMD} down -v --remove-orphans
            info "모든 컨테이너와 볼륨이 삭제되었습니다."
        else
            info "취소되었습니다."
        fi
    else
        ${DOCKER_COMPOSE_CMD} down --remove-orphans
        info "모든 컨테이너가 중지되었습니다. (볼륨은 보존)"
    fi
}

################################################################################
# Internal Helpers
################################################################################

_wait_healthy() {
    local max_wait="${1:-120}"
    local elapsed=0
    info "서비스 헬스 체크 중... (최대 ${max_wait}초)"

    while [[ ${elapsed} -lt ${max_wait} ]]; do
        # docker ps로 health=starting 상태 컨테이너 수 확인
        local starting_count
        starting_count=$(docker ps --filter "health=starting" --format "{{.Names}}" 2>/dev/null | wc -l || echo 0)
        starting_count=$(echo "$starting_count" | tr -d '[:space:]')

        if [[ "${starting_count}" -eq 0 ]]; then
            # 시작 중인 컨테이너가 없으면 모두 healthy 또는 no-healthcheck
            info "[OK] 모든 서비스가 정상 실행 중입니다!"
            return 0
        fi

        printf "\r  ... 대기 중... (%ds/%ds) -- 시작 중인 서비스: %s개" "${elapsed}" "${max_wait}" "${starting_count}"
        sleep 5
        elapsed=$((elapsed + 5))
    done

    echo ""
    warn "[WARN]  일부 서비스가 아직 준비 중입니다."
    echo ""
    docker ps --format "table {{.Names}}\t{{.Status}}" | sort
    echo ""
    warn "로그 확인: ./project.sh logs <service>"
    return 1
}

_print_urls() {
    echo ""
    echo -e "🌐 ${BOLD}서비스 접속 URL:${NC}"
    echo "  Frontend:     http://localhost:${FRONTEND_PORT:-30001}"
    echo "  Backend API:  http://localhost:${API_PORT:-28001}/docs"
    echo "  Crawler:      http://localhost:${CRAWLER_PORT:-28002}"
    echo "  Trading Bot:  http://localhost:${TRADINGBOT_PORT:-28003}"
    echo "  Kibana:       http://localhost:15601  (--profile monitoring)"
}

# --- collect-errors (Docker 에러 로그 수집) ----------------------------------
cmd_collect_errors() {
    local since="${1:-1h}"
    step "Docker 서비스 에러 로그를 수집합니다 (since: ${since})..."
    _run_python "${PROJECT_ROOT}/scripts/collect_docker_errors.py" --since "${since}" --json
    info "에러 로그 수집 완료! logs/ 폴더를 확인하세요."
}

# --- watch-errors (Docker 에러 로그 실시간 감시) ----------------------------
cmd_watch_errors() {
    local interval="${1:-300}"
    step "Docker 에러 로그 실시간 감시를 시작합니다 (간격: ${interval}초)..."
    _run_python "${PROJECT_ROOT}/scripts/collect_docker_errors.py" --watch --interval "${interval}" --json
}

# --- pipeline (추천 파이프라인 수동 실행) ------------------------------------
cmd_pipeline() {
    local subcmd="${1:-run}"
    check_docker
    cd "${PROJECT_ROOT}"

    case "${subcmd}" in
        run)
            step "AI 추천 파이프라인을 수동 실행합니다..."
            local crawler_running
            crawler_running=$(docker inspect -f '{{.State.Running}}' trading_crawler 2>/dev/null || echo "false")
            if [[ "${crawler_running}" != "true" ]]; then
                error "Crawler 컨테이너가 실행 중이 아닙니다. './project.sh start crawler'를 먼저 실행하세요."
            fi
            info "파이프라인 실행 중... (LLM 호출 포함, 3-10분 소요)"
            curl -sf -X POST "http://localhost:28002/api/v1/pipeline/recommendations/run" \
                -H "Content-Type: application/json" \
                -d '{}' --max-time 600 | python -m json.tool 2>/dev/null || echo "(timeout or error)"
            echo ""
            info "파이프라인 실행 완료! DB에서 추천 종목을 확인하세요."
            ;;
        status)
            step "최신 파이프라인 실행 결과를 조회합니다..."
            curl -sf "http://localhost:28002/api/v1/pipeline/recommendations/latest" \
                --max-time 10 | python -m json.tool 2>/dev/null || echo "(Crawler 응답 없음)"
            ;;
        history)
            step "파이프라인 실행 이력을 조회합니다..."
            curl -sf "http://localhost:28002/api/v1/pipeline/runs" \
                --max-time 10 | python -m json.tool 2>/dev/null || echo "(Crawler 응답 없음)"
            ;;
        *)
            echo "사용법: ./project.sh pipeline <command>"
            echo ""
            echo "Commands:"
            echo "  run       추천 파이프라인 수동 실행 (3-10분 소요)"
            echo "  status    최신 추천 결과 조회"
            echo "  history   파이프라인 실행 이력"
            ;;
    esac
}

# --- seed-data (OHLCV/뉴스 데이터 수동 수집) --------------------------------
cmd_seed_data() {
    local target="${1:-all}"
    check_docker
    cd "${PROJECT_ROOT}"

    local crawler_running
    crawler_running=$(docker inspect -f '{{.State.Running}}' trading_crawler 2>/dev/null || echo "false")
    if [[ "${crawler_running}" != "true" ]]; then
        error "Crawler 컨테이너가 실행 중이 아닙니다. './project.sh start crawler'를 먼저 실행하세요."
    fi

    case "${target}" in
        all)
            step "전체 데이터 수집을 트리거합니다 (뉴스 + OHLCV)..."
            curl -sf -X POST "http://localhost:28002/api/v1/collect/news" --max-time 300 || true
            curl -sf -X POST "http://localhost:28002/api/v1/collect/ohlcv" --max-time 600 || true
            info "데이터 수집이 트리거되었습니다. 크롤러 로그를 확인하세요: ./project.sh logs crawler"
            ;;
        news)
            step "뉴스 수집을 트리거합니다..."
            curl -sf -X POST "http://localhost:28002/api/v1/collect/news" --max-time 300 || true
            ;;
        ohlcv)
            step "OHLCV 데이터 수집을 트리거합니다..."
            curl -sf -X POST "http://localhost:28002/api/v1/collect/ohlcv" --max-time 600 || true
            ;;
        *)
            echo "사용법: ./project.sh seed-data [all|news|ohlcv]"
            ;;
    esac
}

################################################################################
# Help
################################################################################

cmd_help() {
    echo ""
    echo -e "  ${BOLD}+=======================================================+${NC}"
    echo -e "  ${BOLD}||     KIS Trading Platform -- Project Manager v4.1      ||${NC}"
    echo -e "  ${BOLD}+=======================================================+${NC}"
    echo ""
    echo -e "${BOLD}사용법:${NC} ./project.sh <command> [options]"
    echo ""
    echo -e "${BOLD}서비스 관리:${NC}"
    echo "  start [svc...]    Docker 컨테이너 시작 (전체 또는 특정 서비스)"
    echo "  stop  [svc...]    Docker 컨테이너 중지"
    echo "  restart [svc...]  서비스 재시작"
    echo "  infra             인프라만 시작 (db, redis)"
    echo "  monitoring [start|stop]  모니터링 스택 (ES, Kibana, Filebeat)"
    echo "  down [--volumes]  전체 중지 (--volumes: 볼륨 포함 삭제 [WARN])"
    echo ""
    echo -e "${BOLD}빌드 & 배포:${NC}"
    echo "  build [svc...]    Docker 이미지 빌드"
    echo "  rebuild [svc...]  --no-cache 빌드 후 재시작"
    echo "  deploy            🚀 프로덕션 배포 (정리 + 재빌드 + 검증 + 모니터링)"
    echo "  pull              최신 베이스 이미지 업데이트"
    echo ""
    echo -e "${BOLD}개발:${NC}"
    echo "  dev <target>      로컬 개발 모드 (backend|crawler|bot|frontend)"
    echo "  install           초기 설정 (venv + 패키지 + .env)"
    echo "  test [target]     테스트 (all|backend|crawler|bot|shared|unit|integration|<path>)"
    echo ""
    echo -e "${BOLD}데이터베이스:${NC}"
    echo "  db migrate        Alembic upgrade head"
    echo "  db revision [msg] 새 마이그레이션 생성"
    echo "  db downgrade [n]  다운그레이드"
    echo "  db history        마이그레이션 기록"
    echo "  db current        현재 상태"
    echo "  db reset          DB 초기화 ([WARN] 데이터 삭제)"
    echo ""
    echo -e "${BOLD}진단:${NC}"
    echo "  status            서비스 상태 + 헬스 체크"
    echo "  health [timeout]  헬스 체크 대기 (기본: 60초)"
    echo "  logs [service]    로그 확인 (follow 모드)"
    echo "  collect-errors    Docker 에러 로그 수집 (logs/ 폴더)   *자동 기록 외 수동 수집"
    echo "  exec <svc> [cmd]  컨테이너 쉘 접속"
    echo ""
    echo -e "${BOLD}AI 파이프라인:${NC}"
    echo "  pipeline run      AI 추천 파이프라인 수동 실행 (3-10분)"
    echo "  pipeline status   최신 추천 결과 조회"
    echo "  pipeline history  파이프라인 실행 이력"
    echo "  seed-data [target] 데이터 수집 트리거 (all|news|ohlcv)"
    echo ""
    echo -e "${BOLD}기타:${NC}"
    echo "  clean [--all]     캐시 정리 (--all: venv 포함)"
    echo "  help              이 도움말 표시"
    echo ""
    echo -e "${BOLD}예제:${NC}"
    echo "  ./project.sh start                 # 전체 시작"
    echo "  ./project.sh start backend db      # 특정 서비스만 시작"
    echo "  ./project.sh rebuild backend       # Backend만 재빌드"
    echo "  ./project.sh dev backend           # Backend 로컬 개발 모드"
    echo "  ./project.sh exec backend          # Backend 컨테이너 접속"
    echo "  ./project.sh exec db psql          # PostgreSQL CLI 접속"
    echo "  ./project.sh db migrate            # DB 마이그레이션"
    echo "  ./project.sh test backend          # Backend 테스트만 실행"
    echo "  ./project.sh logs crawler          # Crawler 로그 확인"
    echo "  ./project.sh pipeline run          # AI 추천 파이프라인 실행"
    echo "  ./project.sh seed-data ohlcv       # OHLCV 데이터 수집"
    echo ""
}

################################################################################
# Main
################################################################################

main() {
    local command="${1:-help}"
    shift 2>/dev/null || true

    case "${command}" in
        install)           cmd_install ;;
        start)             cmd_start "$@" ;;
        stop)              cmd_stop "$@" ;;
        restart)           cmd_restart "$@" ;;
        infra)             cmd_infra ;;
        monitoring)        cmd_monitoring "$@" ;;
        down)              cmd_down "$@" ;;
        build)             cmd_build "$@" ;;
        rebuild)           cmd_rebuild "$@" ;;
        deploy)            cmd_deploy "$@" ;;
        pull)              cmd_pull ;;
        dev)               cmd_dev "$@" ;;
        status)            cmd_status ;;
        health)            cmd_health "$@" ;;
        logs)              cmd_logs "$@" ;;
        collect-errors)    cmd_collect_errors "$@" ;;
        watch-errors)      cmd_watch_errors "$@" ;;
        pipeline)          cmd_pipeline "$@" ;;
        seed-data)         cmd_seed_data "$@" ;;
        exec)              cmd_exec "$@" ;;
        db)                cmd_db "$@" ;;
        test)              cmd_test "$@" ;;
        clean)             cmd_clean "$@" ;;
        help|--help|-h)    cmd_help ;;
        *)
            warn "알 수 없는 명령어: ${command}"
            cmd_help
            exit 1
            ;;
    esac
}

main "$@"
