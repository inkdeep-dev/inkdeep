#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd -- "$script_dir/../.." && pwd)"
headless_settings="$repo_root/.claude/headless-settings.json"

usage() {
  echo "usage: $0 <product-owner|game-designer|developer|reviewer> [prompt ...]" >&2
  echo "       printf '%s\\n' 'prompt' | $0 <role>" >&2
}

role="${1:-}"
if [ -z "$role" ]; then
  usage
  exit 2
fi
shift

case "$role" in
  product-owner|game-designer|developer)
    default_model="deepseek-ai/DeepSeek-V4.1-Flash"
    ;;
  reviewer)
    default_model="nvidia/GLM-5.3-NVFP4"
    ;;
  *)
    usage
    exit 2
    ;;
esac

model="${AGENT_MODEL:-$default_model}"

if ! command -v claude >/dev/null 2>&1; then
  echo "run-role: claude CLI not found in PATH" >&2
  exit 127
fi

if [ -z "${FCS_ONPREM_KEY:-}" ]; then
  echo "run-role: FCS_ONPREM_KEY is not set" >&2
  exit 2
fi

if [ ! -f "$headless_settings" ]; then
  echo "run-role: missing $headless_settings" >&2
  exit 2
fi

if [ "$#" -gt 0 ]; then
  prompt="$*"
else
  prompt="$(cat)"
fi

if [ -z "${prompt//[[:space:]]/}" ]; then
  echo "run-role: empty prompt" >&2
  exit 2
fi

unset GH_TOKEN GITHUB_TOKEN GH_ENTERPRISE_TOKEN GITHUB_ENTERPRISE_TOKEN GITHUB_ACTIONS
unset ANTHROPIC_API_KEY ANTHROPIC_MODEL
unset CLAUDE_CODE_USE_BEDROCK CLAUDE_CODE_USE_VERTEX CLAUDE_CODE_USE_FOUNDRY
unset AWS_BEARER_TOKEN_BEDROCK

export ANTHROPIC_BASE_URL="https://fhgenie.fraunhofer.de"
export ANTHROPIC_AUTH_TOKEN="$FCS_ONPREM_KEY"
export MAX_THINKING_TOKENS="0"
export CLAUDE_CODE_MAX_CONTEXT_TOKENS="200000"
export CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1"
export AGENT_ROLE="$role"

echo "run-role: role=$role model=$model" >&2
cd "$repo_root"
exec claude -p \
  --agent "$role" \
  --model "$model" \
  --permission-mode bypassPermissions \
  --settings "$headless_settings" \
  --output-format "${CLAUDE_OUTPUT_FORMAT:-text}" \
  "$prompt"
