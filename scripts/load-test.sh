#!/bin/sh
# Lab 3 负载脚本：在集群内的临时 Pod 里持续访问 api Service，结束后 Pod 自动删除。
#
# 用法（仓库根目录，Git Bash / WSL）：
#   sh scripts/load-test.sh                        # 默认 300 秒、4 个并发
#   DURATION=420 WORKERS=6 sh scripts/load-test.sh
#
# 可调的环境变量：
#   DURATION      总时长（秒），默认 300
#   WORKERS       高峰期并发数，1～28，默认 4。前 1/5 和后 1/5 时间只有 1 个并发，中间全部运行
#   PAUSE         每次请求后的停顿（秒），默认 0.2
#   KUBE_CONTEXT  目标集群的 context，默认用当前的
#   IMAGE         临时 Pod 的镜像，默认 curlimages/curl:8.11.1
#
# 每个并发循环执行：查场地 ×2、查预约 ×4、创建预约（201）、同一时段再创建（409）、取消刚才的预约（200）。
# 预约日期固定在 2030 年 3 月，用完即取消，所以可以反复运行，不会占住时段。
# 每次请求都新建连接，由 Service 重新选择 Pod，否则长连接会一直落在同一个 Pod 上。
set -eu

DURATION="${DURATION:-300}"
WORKERS="${WORKERS:-4}"
PAUSE="${PAUSE:-0.2}"
IMAGE="${IMAGE:-curlimages/curl:8.11.1}"

case "$DURATION$WORKERS" in *[!0-9]*) echo 'DURATION 和 WORKERS 必须是整数' >&2; exit 1 ;; esac
if [ "$WORKERS" -lt 1 ] || [ "$WORKERS" -gt 28 ]; then echo 'WORKERS 必须在 1～28 之间' >&2; exit 1; fi
if [ "$DURATION" -lt 10 ]; then echo 'DURATION 不能小于 10' >&2; exit 1; fi

# ---------- 在本机：创建临时 Pod，把本脚本从标准输入传进去执行 ----------
if [ "${LOAD_TEST_INSIDE:-}" != 1 ]; then
  # 防止 Git Bash 改写参数里的路径
  export MSYS_NO_PATHCONV=1
  exec kubectl ${KUBE_CONTEXT:+--context "$KUBE_CONTEXT"} -n venue-booking run "load-test-$(date +%s)" \
    --rm -i --restart=Never --image="$IMAGE" --labels=app=load-test \
    --env=LOAD_TEST_INSIDE=1 --env="DURATION=$DURATION" --env="WORKERS=$WORKERS" --env="PAUSE=$PAUSE" \
    --command -- sh -s < "$0"
fi

# ---------- 在 Pod 里：发请求并统计 ----------
BASE="${BASE:-http://api:8080/api}"
export TZ=CST-8   # 北京时间，方便和 Grafana 的时间范围对照
DIR="$(mktemp -d)"
START="$(date +%s)"
END=$((START + DURATION))
RAMP=$((DURATION / 5))

# request <编号> <方法> <路径> [请求体]：记录"状态码 Pod 名"，000 表示连不上或超时
request() {
  if [ -n "${4:-}" ]; then set -- "$@" -H 'Content-Type: application/json' -d "$4"; else set -- "$1" "$2" "$3" ''; fi
  worker="$1"; method="$2"; path="$3"; shift 4
  curl -s -o "$DIR/body.$worker" --connect-timeout 3 --max-time 10 -X "$method" "$@" \
    -w '%{http_code} %header{x-instance-id}\n' "$BASE$path" >> "$DIR/log.$worker" || true
  sleep "$PAUSE"
}

# work <编号> <开始时刻> <结束时刻>：每个编号用自己的一天，互不冲突
work() {
  while [ "$(date +%s)" -lt "$2" ]; do sleep 1; done
  day="$(printf '2030-03-%02d' "$1")"
  # 先取消上次中途退出时遗留的负载预约（只认 load-test 的），否则那些时段会一直是 409
  curl -s --max-time 10 "$BASE/reservations?status=ACTIVE&reservationDate=$day&pageSize=100" \
    | grep -o '"bookerName":"load-test","endTime":"[^"]*","id":"[0-9]*"' | sed 's/.*"id":"//; s/"//' \
    | while read -r old; do curl -s -o /dev/null --max-time 10 -X POST "$BASE/reservations/$old/cancel"; done || true
  n=0
  while [ "$(date +%s)" -lt "$3" ]; do
    hour="$(printf '%02d' $((9 + n % 10)))"
    n=$((n + 1))
    slot="{\"venueId\":\"1\",\"bookerName\":\"load-test\",\"reservationDate\":\"$day\",\"startTime\":\"$hour:00:00\",\"endTime\":\"$hour:30:00\",\"purpose\":\"load-test\"}"
    request "$1" GET '/venues'
    request "$1" GET '/reservations?page=1&pageSize=20'
    request "$1" GET "/reservations?venueId=1&reservationDate=$day"
    : > "$DIR/body.$1"
    request "$1" POST /reservations "$slot"
    id="$(grep -o '"id":"[0-9]*"' "$DIR/body.$1" | head -n 1 | tr -cd '0-9' || true)"
    request "$1" POST /reservations "$slot"
    request "$1" GET '/venues'
    request "$1" GET '/reservations?status=ACTIVE'
    request "$1" GET "/reservations?reservationDate=$day"
    if [ -n "$id" ]; then request "$1" POST "/reservations/$id/cancel"; fi
  done
}

summary() { cat "$DIR"/log.* 2>/dev/null | awk "$1" | sort | tr '\n' ' '; }

echo "开始 $(date '+%F %T')（北京时间） 时长 ${DURATION}s 高峰并发 $WORKERS 目标 $BASE"
work 1 "$START" "$END" &
i=2
while [ "$i" -le "$WORKERS" ]; do
  work "$i" $((START + RAMP)) $((END - RAMP)) &
  i=$((i + 1))
done

# 每 10 秒输出这段时间内各状态码的新增次数，实验 C 里可以直接当时间线用
: > "$DIR/previous"
while [ "$(date +%s)" -lt "$END" ]; do
  sleep 10
  cat "$DIR"/log.* 2>/dev/null | awk '{c[$1]++} END {for (s in c) print s, c[s]}' > "$DIR/current"
  printf '%s ' "$(date '+%T')"
  awk 'FILENAME == ARGV[1] {p[$1] = $2; next} $2 > p[$1] {print $1 "=" $2 - p[$1]}' \
    "$DIR/previous" "$DIR/current" | sort | tr '\n' ' '
  echo
  mv "$DIR/current" "$DIR/previous"
done
wait

echo "结束 $(date '+%F %T')（北京时间）"
echo "状态码合计：$(summary '{c[$1]++} END {for (s in c) print s "=" c[s]}')"
echo "各 Pod 处理数：$(summary '$2 != "" {c[$2]++} END {for (p in c) print p "=" c[p]}')"
rm -rf "$DIR"
