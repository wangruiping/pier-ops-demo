#!/bin/sh
# Synthetic transcript. Keep the short-lived capability private.
set -eu
base="http://127.0.0.1:${INTAKE_PORT:-8277}/api/v1/agent/sessions"
result=$(curl --fail --silent --show-error -H 'Content-Type: application/json' -d '{}' "$base")
sid=$(printf '%s' "$result" | python3 -c 'import json,sys; print(json.load(sys.stdin)["session_id"])')
token=$(printf '%s' "$result" | python3 -c 'import json,sys; print(json.load(sys.stdin)["session_token"])')
for answer in 同意开始 小鹭 '91 年 5 月' 住浮标小区附近 培训多久 全职 自备一辆 下个礼拜 头一回 确认提交; do
  reply=$(curl --silent --show-error --fail -H 'Content-Type: application/json' -H "X-Session-Token: $token" -d "{\"text\":\"$answer\"}" "$base/$sid/messages")
  printf '%s\n' "$reply" | python3 -c 'import json,sys; r=json.load(sys.stdin); print(str(r["progress"]["done"])+"/7 ",r["reply"],r["actions"])'
done
printf '%s\n' "$reply" | python3 -c 'import json,sys; r=json.load(sys.stdin); assert r["progress"]["done"]==7 and r["candidate"]["status"]=="complete";print(json.dumps({k:r["candidate"][k] for k in ["birth_ym","area_text","job_type","has_ebike","start_text","experience_text","status"]},ensure_ascii=False))'
