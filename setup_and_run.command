#!/bin/bash
# macOS Terminal, including Apple's Bash 3.2. Local Linux containers only.
set +x
set -euo pipefail
umask 077
unset CDPATH
cd -P -- "$(dirname -- "$0")"
release=2026.12.24.2
source_name=menu
profile=
port=3300
rows=
schema=
offline=no
check=no
browser=yes
interactive=no
settings=.laptop.local
marker=.laptop-models.local
ready=.laptop-ready.local

die() { printf 'Customer 360 — %s\n' "$1" >&2; exit 1; }
usage() {
    cat <<'USAGE'
Usage: ./setup_and_run.command [--source OracleCheck|Oracle|PostgreSQL|Resume|Stage|Stop]
       [--model-profile Search|Lite|Full] [--offline] [--check-only] [--no-browser]
       [--port PORT] [--expected-rows N] [--source-schema NAME]
Use --check-only for a local configuration check. OracleCheck tests access without copying.
Enter database credentials only in the private reader prompts.
USAGE
}
while (($#)); do
    case "$1" in
        --source|--model-profile|--port|--expected-rows|--source-schema)
            (($# >= 2)) || die "Missing value for $1."
            case "$1" in
                --source) source_name=$2 ;;
                --model-profile) profile=$2 ;;
                --port) port=$2 ;;
                --expected-rows) rows=$2 ;;
                --source-schema) schema=$2 ;;
            esac
            shift ;;
        --stop) source_name=Stop ;;
        --offline) offline=yes ;;
        --check-only) check=yes ;;
        --no-browser) browser=no ;;
        --help|-h) usage; exit 0 ;;
        *) usage >&2; exit 2 ;;
    esac
    shift
done
[[ $port =~ ^[1-9][0-9]{0,4}$ ]] && ((port <= 65535)) || die 'Use a port from 1 to 65535.'
[[ -z $rows || $rows =~ ^[1-9][0-9]{0,17}$ ]] || die 'Expected rows must be a positive integer.'
schema_pattern='^[a-zA-Z_][a-zA-Z0-9_$#]{0,127}$'
[[ -z $schema || $schema =~ $schema_pattern ]] || die 'Enter a valid source schema name.'
case "$profile" in ''|Search|Lite|Full) ;; *) die 'Choose Search, Lite or Full.' ;; esac

# Compose must not inherit credentials, alternate files or active profiles.
while IFS= read -r variable; do
    case "$variable" in C360_*|COMPOSE_*|ORACLE_*|POSTGRES_*) unset "$variable" ;; esac
done < <(compgen -e)
export C360_LOCAL_PORT="$port"

for part in "$settings" "$marker" "$ready"; do
    [[ ! -L "$part" ]] || die 'Linked settings are not supported.'
    if [[ -e "$part" ]]; then
        [[ -f "$part" && -O "$part" ]] || die 'Use your own local settings files.'
        if [[ $check != yes ]]; then chmod 600 "$part"; fi
    fi
done
if [[ $source_name == menu && $check != yes ]]; then
    interactive=yes
    default=8
    if [[ -f $ready ]]; then default=1; elif [[ $offline == yes ]]; then default=5; fi
    printf '%s\n' 'Customer 360  |  macOS workstation' \
        '1  Open my local snapshot' \
        '2  Check and copy the approved Oracle sources into local PostgreSQL' \
        '3  Copy from an approved PostgreSQL server' \
        '5  Check local prerequisites' \
        '7  Prepare images and model files without connecting to the bank' \
        '8  Check Oracle access and all 24 projections without copying rows' \
        '0  Stop the local workspace'
    read -r -p "Choose a task [$default] " choice
    case "${choice:-$default}" in
        1) source_name=Resume ;; 2) source_name=Oracle ;; 3) source_name=PostgreSQL ;;
        5) check=yes ;; 7) source_name=Stage ;; 8) source_name=OracleCheck ;;
        0) source_name=Stop ;; *) die 'Choose one of the listed options.' ;;
    esac
fi
case "$source_name" in
    menu|Stage|Resume|Stop) ;;
    OracleCheck|Oracle|PostgreSQL)
        [[ $offline == no || $check == yes ]] || die 'External database access is disabled in offline mode.' ;;
    *) die 'Unsupported data source. Use --help to see the choices.' ;;
esac
if [[ $source_name != Stop ]]; then
    for part in backend/app/data/retrieval-v3.json.gz backend/app/agents/{intent-models,scope-models}.json.gz \
        backend/app/db/{import_export,laptop_setup,oracle_refresh}.py frontend/package-lock.json; do
        [[ -f $part && -s $part && ! -L $part ]] || die "Extract the entire release. Missing or invalid $part."
    done
fi

command -v docker >/dev/null || die 'Start Docker Desktop with Linux containers and run setup again.'
local_socket() { [[ $1 =~ ^unix:///[^/[:space:]][^[:cntrl:]]*$ ]]; }
if [[ -n ${DOCKER_HOST:-} ]]; then
    local_socket "$DOCKER_HOST" || die 'Select a local Docker socket.'
fi
endpoint=$(docker context inspect --format '{{.Endpoints.docker.Host}}' 2>/dev/null) || die 'Check the Docker context.'
local_socket "$endpoint" || die 'Select the local Docker Desktop context.'
[[ $(docker info --format '{{.OSType}}' 2>/dev/null) == linux ]] || die 'Start Docker Desktop with Linux containers.'
docker compose version >/dev/null || die 'Docker Compose v2 is required.'

# One local project and volume set per Docker Desktop account.
lock="${TMPDIR:-/tmp}/customer360-laptop-$(id -u).lock"
mkdir "$lock" 2>/dev/null || die 'Another setup is running or a previous setup lock remains.'
temp=
cleanup() {
    if [[ -n $temp ]]; then rm -f -- "$temp"; fi
    rmdir "$lock" 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 130' INT TERM HUP
save_marker() {
    temp=$(mktemp .c360-state.XXXXXXXX)
    printf '%s' "$2" > "$temp"
    mv -f "$temp" "$1"
    temp=
}
prior=
if [[ -f $marker ]]; then
    case "$(cat "$marker")" in
        *-Search) prior=Search ;; *-Lite) prior=Lite ;; *-Full) prior=Full ;;
        *) die 'Unknown model profile marker. Check the local installation.' ;;
    esac
fi
if [[ $interactive == yes && -z $profile && -z $prior && $check == no &&
      $source_name != Stop && $source_name != OracleCheck ]]; then
    printf '%s\n' '1  Search   Local routing models only' \
        '2  Lite     Local routing models, Qwen 3B and BGE-M3' \
        '3  Full     Local routing models, Qwen 7B and 3B, and BGE-M3' \
        'Lite and Full need staged weights or a first download of several GB.'
    read -r -p "Model profile [2] " choice
    case "${choice:-2}" in
        1) profile=Search ;; 2) profile=Lite ;; 3) profile=Full ;; *) die 'Choose a listed profile.' ;;
    esac
fi
profile=${profile:-${prior:-Lite}}
stamp="$release-$profile"
files=(-f compose.laptop.yml)
if [[ $profile != Search || ( $source_name == Stop && $prior != Search ) ]]; then
    files+=(-f compose.laptop-models.yml)
fi
if [[ $profile == Lite ]]; then files+=(-f compose.laptop-lite.yml); fi
if [[ $check == yes || $source_name == Oracle* || $source_name == PostgreSQL ]]; then
    files+=(-f compose.laptop-import.yml)
fi
compose() {
    docker compose --project-name customer360-laptop --env-file "$settings" "${files[@]}" "$@"
}
if [[ $check == yes ]]; then
    settings=.env.example
    export C360_LOCAL_DB_KEY=check C360_LOCAL_SESSION_KEY=check C360_RUNTIME_PASSWORD=check
    compose config --quiet >/dev/null 2>&1 || die 'Local Compose configuration check failed.'
    echo 'Local prerequisites passed. No services or reporting database were changed.'
    exit 0
fi

# Never source this file as a shell script. Only the three generated keys are accepted.
if [[ ! -f $settings ]]; then
    [[ $source_name != Resume && $source_name != Stop ]] || die 'Restore the original .laptop.local before resuming.'
    existing=$(docker volume ls --quiet --filter name=customer360-laptop_local_data)
    [[ -z $existing ]] || die 'A laptop volume already exists. Restore its original .laptop.local.'
    temp=$(mktemp .c360-settings.XXXXXXXX)
    for key in C360_LOCAL_DB_KEY C360_LOCAL_SESSION_KEY C360_RUNTIME_PASSWORD; do
        value=$(openssl rand -hex 32)
        [[ $value =~ ^[0-9a-f]{64}$ ]] || die 'Could not generate the local settings.'
        printf '%s=%s\n' "$key" "$value" >> "$temp"
        unset value
    done
    # Link without overwriting any settings created concurrently.
    ln "$temp" "$settings"
    rm -f "$temp"
    temp=
fi
awk -F= '
    { sub(/\r$/, "", $2) }
    NF!=2 || $1 !~ /^C360_(LOCAL_DB_KEY|LOCAL_SESSION_KEY|RUNTIME_PASSWORD)$/ ||
        $2 !~ /^[a-f0-9]+$/ || length($2)!=64 || seen[$1]++ || used[$2]++ { bad=1 }
    END { exit bad || NR!=3 }
' "$settings" || die 'Use only the original generated .laptop.local settings.'
compose config --quiet >/dev/null 2>&1 || die 'Local Compose configuration check failed.'
if [[ $source_name == Stop ]]; then compose stop; exit 0; fi

ensure_image() {
    local present
    present=$(docker image ls --quiet "$1")
    if [[ -n $present ]]; then return; fi
    [[ $offline == no ]] || die "Required offline image missing: $1."
    if [[ -n $2 ]]; then compose build "$2"; else docker pull "$1"; fi
}
ensure_image pgvector/pgvector:pg17 ''
ensure_image "customer360-laptop-backend:$release" backend
reader() {
    local args
    args=(run --rm --no-deps --pull never)
    case "$source_name" in
        OracleCheck) args+=(oracle-reader --check-only) ;;
        Oracle) args+=(oracle-reader) ;;
        PostgreSQL) args+=(external-reader --prompt-source-dsn) ;;
    esac
    if [[ -n $rows ]]; then args+=(--expected-rows "$rows"); fi
    if [[ -n $schema ]]; then args+=(--source-schema "$schema"); fi
    compose "${args[@]}"
}
if [[ $source_name == OracleCheck ]]; then
    compose up -d --wait --wait-timeout 180 --no-build --pull never postgres
    reader
    exit 0
fi
ensure_image redis:7-alpine ''
ensure_image "customer360-laptop-frontend:$release" frontend
compose up -d --wait --wait-timeout 180 --no-build --pull never postgres redis
maintain() {
    compose run --rm --no-deps --pull never maintenance /app/.venv/bin/python -m "$@"
}
maintain app.db.laptop_setup prepare
maintain app.agents.deploy
has_model() {
    awk -v required="$1" '$1 == required { found=1 } END { exit !found }' <<< "$tags"
}
downloader() { compose -f compose.laptop-download.yml "$@"; }
provision_models() {
    local model tags complete
    local bases=(qwen2.5:3b bge-m3:latest)
    if [[ $profile == Full ]]; then bases+=(qwen2.5:7b); fi
    ensure_image ollama/ollama:0.40.25 ''
    if [[ -f $marker && $(cat "$marker") == "$stamp" ]]; then
        compose up -d --no-build --pull never --wait --wait-timeout 180 ollama
        tags=$(compose exec -T ollama ollama list)
        complete=yes
        for model in "${bases[@]}" c360-{customer-360,rm,ceo,cfo,head-of-business,marketing,credit,agency-banking}:v1; do
            if ! has_model "$model"; then complete=no; fi
        done
        if [[ $complete == yes ]]; then maintain app.db.seed_catalog; return; fi
    fi
    compose stop frontend backend
    save_marker "$marker" "pending-$profile"
    if [[ $offline == no ]]; then
        compose stop ollama
        # Keep the outbound downloader away from the database network. Remove
        # it even when a pull fails or the user interrupts setup.
        (
            trap 'downloader rm -s -f downloader' EXIT
            downloader up -d --no-build --pull never --wait --wait-timeout 180 downloader
            tags=$(downloader exec -T downloader ollama list)
            for model in "${bases[@]}"; do
                if ! has_model "$model"; then downloader exec -T downloader ollama pull "$model"; fi
            done
        )
    fi
    compose up -d --no-build --pull never --wait --wait-timeout 180 ollama
    compose run --rm -T --no-deps --pull never -e APP_ENV=production maintenance \
        /app/.venv/bin/python -m app.agents.bootstrap_models --offline
}
if [[ $profile != Search ]]; then
    provision_models
elif [[ $prior == Lite || $prior == Full ]]; then
    compose stop frontend backend
    compose -f compose.laptop-models.yml stop ollama
fi
save_marker "$marker" "$stamp"
if [[ $source_name == Stage ]]; then
    echo 'Local setup complete. On the approved network, use OracleCheck before choosing Oracle.'
    exit 0
fi
if [[ $source_name == Oracle || $source_name == PostgreSQL ]]; then
    compose stop frontend backend
    reader
fi
maintain app.db.laptop_setup verify
maintain app.db.laptop_role
compose up -d --wait --wait-timeout 180 --no-build --pull never backend frontend
url="http://127.0.0.1:$port"
# Ignore user curl configuration, avoid proxies, and never print session payloads.
get_status() { curl -q --noproxy '*' --fail --silent --max-time 10 "$url/api/$1"; }
field() { plutil -extract "$1" raw -o - - 2>/dev/null; }
session=$(get_status auth/me) || die 'The local sign-in endpoint did not respond.'
health=$(get_status health) || die 'The local API health check failed.'
[[ $(field auth_enabled <<< "$session") == true &&
   $(field demo_enabled <<< "$session") == false &&
   $(field demo_only <<< "$session") == false &&
   $(field status <<< "$health") == ok &&
   $(field release <<< "$health") == "$release" ]] || die 'Could not verify a staff-only session and matching release.'
save_marker "$ready" ready
printf 'Customer 360 is ready at %s\n' "$url"
if [[ $browser == yes ]]; then open -a Safari "$url"; fi
