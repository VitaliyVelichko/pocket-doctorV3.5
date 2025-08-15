#!/usr/bin/env bash
set -e
BASE=${1:-http://localhost:8000}
LOGIN=$(curl -s -X POST $BASE/v1/auth/login -H 'Content-Type: application/json' -d '{"email":"test@example.com","password":"demo1234"}')
TOK=$(echo "$LOGIN" | python - <<'PY'
import sys, json; print(json.load(sys.stdin)['access_token'])
PY
)
auth() { echo "Authorization: Bearer $TOK"; }

echo "Import sample events:"
curl -s -H "$(auth)" -H 'Content-Type: application/json' -d @static/samples/timeseries_events.json $BASE/v2/import/applehealth | jq .

echo "Daily overview:"
curl -s -H "$(auth)" "$BASE/v2/daily/overview" | jq .

echo "Twin simulate:"
curl -s -H "$(auth)" -H 'Content-Type: application/json' -d '{"weeks":8,"plus_walk_min_per_day":30,"weight_change_percent":-5,"meditation_days_per_week":4,"sleep_schedule_shift_min":-30}' $BASE/v2/twin/simulate | jq .

echo "Longevity score:"
curl -s -H "$(auth)" -H 'Content-Type: application/json' -d '{"labs":{"LDL":{"value":148},"HDL":{"value":42},"HbA1c":{"value":6.2},"CRP":{"value":3.2}},"metrics":{"hrv":48,"vo2max":41,"sleep_h":7.0}}' $BASE/v2/longevity/score | jq .

echo "Risk Radar (14d):"
curl -s -H "$(auth)" "$BASE/v2/risk/radar?window_days=14" | jq .

echo "Nutrition estimate:"
curl -s -H "$(auth)" -H 'Content-Type: application/json' -d '{"description":"Білий рис 200г, курка 150г, салат 100г, сік апельсиновий 200мл"}' $BASE/v3/nutrition/estimate | jq .

echo "Cardio Guardian:"
curl -s -H "$(auth)" "$BASE/v3/cardio/guardian/check" | jq .

echo "Coach chat:"
curl -s -H "$(auth)" -H 'Content-Type: application/json' -d '{"message":"Хочу ліпше спати і більше рухатися, але бракує мотивації."}' $BASE/v3/coach/chat | jq .
