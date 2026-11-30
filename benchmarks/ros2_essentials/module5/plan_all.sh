cd "/c/Users/NXTWAVE/OneDrive/Desktop/rm to ppt"
M5=benchmarks/ros2_essentials/module5
plan() {
  u=$1; f=$(ls $M5/Unit_${u}_*.md); r=ros2_m5_u$u; log=runs/_m5_logs/$r.log
  { echo "=== $r new $(date +%T)"
    .venv/Scripts/python -m ppt_agent -v new "$f" --profile ros2_essentials --session $M5/unit${u}_session.toml --run-id $r && \
    echo "=== $r review-deck $(date +%T)" && .venv/Scripts/python -m ppt_agent -v review-deck $r && \
    echo "=== $r revise $(date +%T)" && .venv/Scripts/python -m ppt_agent -v revise $r --with-review
    echo "=== $r done exit=$? $(date +%T)"; } > $log 2>&1
}
mkdir -p runs/_m5_logs
for u in 1 2 3 4 5 6; do plan $u & sleep 2; done
wait
grep -h "=== .* done" runs/_m5_logs/*.log
