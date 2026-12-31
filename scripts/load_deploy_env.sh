load_deploy_env() {
  local env_file="$1"
  local line key value

  [[ -f "$env_file" ]] || return 0

  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line#"${line%%[![:space:]]*}"}"
    [[ -z "$line" || "$line" == \#* ]] && continue
    if [[ "$line" != *=* ]]; then
      echo "Invalid line in $env_file; expected KEY=value." >&2
      return 1
    fi

    key="${line%%=*}"
    value="${line#*=}"
    key="${key%"${key##*[![:space:]]}"}"
    value="${value#"${value%%[![:space:]]*}"}"
    value="${value%"${value##*[![:space:]]}"}"

    if [[ "$value" == \"*\" && "$value" == *\" ]] ||
      [[ "$value" == \'*\' && "$value" == *\' ]]; then
      value="${value:1:${#value}-2}"
    fi

    case "$key" in
      HA_SSH_TARGET)
        if [[ -z "${HA_SSH_TARGET+x}" ]]; then
          HA_SSH_TARGET="$value"
        fi
        ;;
      HA_CONFIG_DIR)
        if [[ -z "${HA_CONFIG_DIR+x}" ]]; then
          HA_CONFIG_DIR="$value"
        fi
        ;;
      HA_SSH_IDENTITY_FILE)
        if [[ -z "${HA_SSH_IDENTITY_FILE+x}" ]]; then
          HA_SSH_IDENTITY_FILE="$value"
        fi
        ;;
      *)
        echo "Unsupported setting '$key' in $env_file." >&2
        return 1
        ;;
    esac
  done < "$env_file"
}

validate_deploy_env() {
  if [[ -z "${HA_SSH_TARGET:-}" ]]; then
    echo "Set HA_SSH_TARGET in .env before deploying." >&2
    return 1
  fi
  if [[ "$HA_SSH_TARGET" == -* || "$HA_SSH_TARGET" == *[[:space:]]* ]]; then
    echo "HA_SSH_TARGET must be a host, user@host, or SSH config alias." >&2
    return 1
  fi
  if [[ "$HA_CONFIG_DIR" != /* || "$HA_CONFIG_DIR" == *[!A-Za-z0-9_./-]* ]]; then
    echo "HA_CONFIG_DIR must be an absolute path using letters, numbers, /, _, ., or -." >&2
    return 1
  fi
}

configure_deploy_ssh() {
  SSH_ARGS=()
  RSYNC_SSH=ssh
  if [[ -n "${HA_SSH_IDENTITY_FILE:-}" ]]; then
    if [[ "$HA_SSH_IDENTITY_FILE" != /* ||
      ! -f "$HA_SSH_IDENTITY_FILE" ||
      ! -r "$HA_SSH_IDENTITY_FILE" ]]; then
      echo "HA_SSH_IDENTITY_FILE must be an absolute path to a readable private-key file." >&2
      return 1
    fi
    SSH_ARGS=(-i "$HA_SSH_IDENTITY_FILE" -o IdentitiesOnly=yes)
    local quoted_identity_file
    quoted_identity_file="${HA_SSH_IDENTITY_FILE//\'/\'\\\'\'}"
    RSYNC_SSH="ssh -i '${quoted_identity_file}' -o IdentitiesOnly=yes"
  else
    SSH_ARGS=()
    RSYNC_SSH=ssh
  fi
}
