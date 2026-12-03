#!/usr/bin/env bash
# DataLaw — run the project locally on Linux (tested target: Linux Mint / Ubuntu).
#
# Usage:
#   ./scripts/datalaw-local.sh                 # interactive menu
#   ./scripts/datalaw-local.sh instalar        # install Docker, uv and JDK 21 (asks for sudo)
#   ./scripts/datalaw-local.sh preparar        # start PostgreSQL, install deps, run migrations
#   ./scripts/datalaw-local.sh restaurar ARQ   # load a database backup (datalaw.dump)
#   ./scripts/datalaw-local.sh status          # what is in the database
#   ./scripts/datalaw-local.sh ingerir [tjsp|stj|tst] [incremental|completa|retomar] [RUN_ID]
#                                              # download more DataJud (CNJ) processes, then rebuild Gold
#   ./scripts/datalaw-local.sh brutos          # reprocess files already in backend/data/raw
#   ./scripts/datalaw-local.sh gold            # rebuild every Gold table
#   ./scripts/datalaw-local.sh coletar "Tema" [paginas]   # collect e-SAJ rulings for a topic
#   ./scripts/datalaw-local.sh analisar        # extract thesis, holding, result and grounds
#   ./scripts/datalaw-local.sh app [porta]     # start the web application (default 8080)
#
# The script always uses the local Docker database, never a shared one.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONTAINER="datalaw_db"
export DATABASE_URL="postgresql+psycopg://datalaw:datalaw@localhost:5432/datalaw_db"
JDBC_URL="jdbc:postgresql://localhost:5432/datalaw_db"
export PATH="$HOME/.local/bin:$PATH"

titulo() { printf '\n\033[1;36m== %s ==\033[0m\n' "$1"; }
ok()     { printf '  \033[32mOK\033[0m  %s\n' "$1"; }
aviso()  { printf '  \033[33m!!\033[0m  %s\n' "$1"; }
falha()  { printf '  \033[31mERRO\033[0m %s\n' "$1" >&2; exit 1; }

docker_cmd() {
    if docker info >/dev/null 2>&1; then docker "$@"; else sudo docker "$@"; fi
}

compose() {
    if docker_cmd compose version >/dev/null 2>&1; then docker_cmd compose "$@"
    elif command -v docker-compose >/dev/null 2>&1; then docker-compose "$@"
    else falha "Docker Compose não encontrado. Rode: $0 instalar"; fi
}

instalar() {
    titulo "Instalar dependências (Docker, uv, JDK 21)"
    sudo apt-get update
    sudo apt-get install -y docker.io curl ca-certificates openjdk-21-jdk
    sudo apt-get install -y docker-compose-v2 2>/dev/null \
        || sudo apt-get install -y docker-compose-plugin 2>/dev/null \
        || sudo apt-get install -y docker-compose
    sudo systemctl enable --now docker
    sudo usermod -aG docker "$USER" || true
    if ! command -v uv >/dev/null 2>&1; then
        curl -LsSf https://astral.sh/uv/install.sh | sh
    fi
    ok "Dependências instaladas."
    aviso "Saia e entre de novo na sessão (ou reinicie) para usar o Docker sem sudo."
}

verificar() {
    command -v docker >/dev/null 2>&1 || falha "Docker não instalado. Rode: $0 instalar"
    command -v uv >/dev/null 2>&1 || falha "uv não instalado. Rode: $0 instalar"
    command -v java >/dev/null 2>&1 || falha "Java não instalado. Rode: $0 instalar"
    java -version 2>&1 | grep -q '"21' || aviso "O projeto usa Java 21; versão encontrada: $(java -version 2>&1 | head -1)"
}

subir_banco() {
    titulo "Subir o PostgreSQL"
    (cd "$ROOT" && compose up -d)
    for _ in $(seq 1 30); do
        if docker_cmd exec "$CONTAINER" pg_isready -U datalaw -d datalaw_db >/dev/null 2>&1; then
            ok "Banco aceitando conexões em localhost:5432"; return
        fi
        sleep 2
    done
    falha "O banco não respondeu. Veja: docker logs $CONTAINER"
}

preparar() {
    verificar
    subir_banco
    titulo "Dependências do backend e migrações"
    (cd "$ROOT/backend" && uv sync --all-groups && uv run alembic upgrade head)
    ok "Backend pronto."
}

restaurar() {
    local arquivo="${1:-$ROOT/datalaw.dump}"
    [[ -f "$arquivo" ]] || falha "Backup não encontrado: $arquivo"
    verificar
    subir_banco
    titulo "Restaurar o backup $arquivo"
    docker_cmd cp "$arquivo" "$CONTAINER:/tmp/datalaw.dump"
    docker_cmd exec "$CONTAINER" pg_restore -U datalaw -d datalaw_db --clean --if-exists --no-owner /tmp/datalaw.dump \
        || aviso "O pg_restore relatou avisos (normal na primeira carga)."
    docker_cmd exec "$CONTAINER" rm -f /tmp/datalaw.dump
    ok "Banco restaurado."
    status
}

sql() { docker_cmd exec "$CONTAINER" psql -U datalaw -d datalaw_db -At -c "$1" 2>/dev/null || echo "-"; }

status() {
    titulo "Situação do banco local"
    echo "  Processos (Silver):        $(sql 'SELECT count(*) FROM silver.processo')"
    echo "  Teses com direção curada:  $(sql 'SELECT count(*) FROM silver.precedente_direcao')"
    echo "  Sentenças do e-SAJ:        $(sql 'SELECT count(*) FROM silver.decisao_esaj')"
    echo "  Sentenças analisadas:      $(sql 'SELECT count(*) FROM silver.decisao_esaj_analise')"
    echo "  Temas com sentenças:"
    sql "SELECT '    - ' || assunto_nome || ' (' || count(*) || ')' FROM silver.decisao_esaj GROUP BY assunto_nome ORDER BY count(*) DESC"
}

chave_datajud() {
    if [[ -n "${DATAJUD_API_KEY:-}" ]]; then return; fi
    if [[ -f "$ROOT/backend/.env" ]] && grep -qE '^\s*DATAJUD_API_KEY\s*=' "$ROOT/backend/.env"; then
        return  # The backend reads backend/.env itself.
    fi
    read -rsp "  Cole a chave pública da API DataJud (não aparece na tela): " DATAJUD_API_KEY; echo
    [[ -n "$DATAJUD_API_KEY" ]] || falha "Nenhuma chave informada."
    export DATAJUD_API_KEY
}

ingerir() {
    local tribunal="${1:-tjsp}" modo="${2:-incremental}" run_id="${3:-}"
    case "$tribunal" in tjsp|stj|tst) ;; *) falha "Tribunal inválido: $tribunal (use tjsp, stj ou tst)" ;; esac
    case "$modo" in incremental|completa|retomar) ;; *) falha "Modo inválido: $modo (use incremental, completa ou retomar)" ;; esac
    verificar
    subir_banco
    titulo "Ingerir dados do DataJud/CNJ ($tribunal, $modo)"
    [[ "$tribunal" == "tst" ]] && aviso "O TST é da Justiça do Trabalho e fica fora do escopo cível do projeto."
    chave_datajud
    local carregado
    carregado="$(sql "SELECT count(*) FROM bronze.datajud_ingestion_state WHERE tribunal_alias = 'api_publica_$tribunal'")"
    if [[ "$modo" == "incremental" && "$carregado" == "0" ]]; then
        aviso "Este tribunal ainda não tem carga histórica neste banco; trocando para carga completa."
        modo="completa"
    fi
    local args=(run python -m data_law.main --tribunal "$tribunal")
    if [[ "$modo" == "completa" ]]; then
        args+=(--full)
        aviso "A carga completa pode levar bastante tempo. Se parar, rode: $0 ingerir $tribunal retomar <RUN_ID do log>"
    elif [[ "$modo" == "retomar" ]]; then
        [[ -n "$run_id" ]] || read -rp "  RUN_ID da execução interrompida: " run_id
        [[ -n "$run_id" ]] || falha "Informe o RUN_ID para retomar."
        args+=(--resume "$run_id")
    fi
    (cd "$ROOT/backend" && uv sync --all-groups -q && uv "${args[@]}")
    gold
}

brutos() {
    verificar
    subir_banco
    titulo "Reprocessar os arquivos brutos de backend/data/raw (sem chamar a API)"
    (cd "$ROOT/backend" && uv run task bronze-load)
    gold
}

gold() {
    titulo "Recalcular a camada Gold"
    (cd "$ROOT/backend" && uv run task gold-load)
}

coletar() {
    local tema="${1:-}" paginas="${2:-3}"
    [[ -n "$tema" ]] || read -rp "  Tema (assunto TPU, ex.: Planos de Saúde): " tema
    titulo "Coletar sentenças do e-SAJ: $tema ($paginas página(s))"
    (cd "$ROOT/backend" && uv run python -m data_law.ingestion.esaj --assunto "$tema" --paginas "$paginas")
    analisar
}

analisar() {
    titulo "Extrair tese, entendimento, resultado e fundamentos"
    (cd "$ROOT/backend" && uv run python -m data_law.transformation.esaj_analise)
}

app() {
    local porta="${1:-8080}"
    verificar
    subir_banco
    if (exec 3<>"/dev/tcp/127.0.0.1/$porta") 2>/dev/null; then
        falha "A porta $porta já está em uso. Use: $0 app 8081"
    fi
    titulo "Subir a aplicação"
    echo "  Quando aparecer 'Started DatalawApplication', abra http://localhost:$porta"
    echo "  Para parar, use Ctrl+C."
    cd "$ROOT/frontend"
    chmod +x mvnw
    ./mvnw spring-boot:run "-Dspring-boot.run.arguments=--server.port=$porta --spring.datasource.url=$JDBC_URL --spring.datasource.username=datalaw --spring.datasource.password=datalaw"
}

menu() {
    while true; do
        titulo "DataLaw — ambiente local (Linux)"
        echo "  1) Instalar dependências (Docker, uv, JDK 21)"
        echo "  2) Preparar (banco, dependências e migrações)"
        echo "  3) Restaurar backup do banco (datalaw.dump)"
        echo "  4) Ver situação do banco"
        echo "  5) Ingerir mais processos do DataJud (CNJ)"
        echo "  6) Reprocessar arquivos brutos já baixados"
        echo "  7) Recalcular a camada Gold"
        echo "  8) Coletar sentenças do e-SAJ para um tema"
        echo "  9) Reanalisar as sentenças"
        echo " 10) Subir a aplicação"
        echo "  0) Sair"
        read -rp "  Escolha: " op
        case "$op" in
            1) instalar ;;
            2) preparar ;;
            3) read -rp "  Arquivo (Enter = $ROOT/datalaw.dump): " a; restaurar "${a:-$ROOT/datalaw.dump}" ;;
            4) status ;;
            5) read -rp "  Tribunal [tjsp, stj, tst] (Enter = tjsp): " t
               read -rp "  Modo [incremental, completa, retomar] (Enter = incremental): " m
               ingerir "${t:-tjsp}" "${m:-incremental}" ;;
            6) brutos ;;
            7) gold ;;
            8) coletar ;;
            9) analisar ;;
            10) read -rp "  Porta (Enter = 8080): " p; app "${p:-8080}" ;;
            0) exit 0 ;;
            *) aviso "Opção inválida." ;;
        esac
    done
}

acao="${1:-menu}"; shift || true
case "$acao" in
    menu) menu ;;
    instalar) instalar ;;
    preparar) preparar ;;
    restaurar) restaurar "$@" ;;
    status) verificar; status ;;
    ingerir) ingerir "$@" ;;
    brutos) brutos ;;
    gold) gold ;;
    coletar) coletar "$@" ;;
    analisar) analisar ;;
    app) app "$@" ;;
    *) sed -n '2,20p' "$0"; exit 2 ;;
esac
