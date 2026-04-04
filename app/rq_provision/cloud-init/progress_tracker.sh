#!/bin/bash
LOG_FILE=${1}
JSON_FILE="./progress.json"

while true; do
	if [ -f "$LOG_FILE" ]; then
		STAGE1=$(grep -E '(Pulled|Created)' "$LOG_FILE" 2>/dev/null | wc -l)
		STAGE2=$(grep -Eo '^#[0-9]+' "$LOG_FILE" 2>/dev/null | sort -u | wc -l)
		cat <<-EOF > "$JSON_FILE.tmp"
		{
			"stage1": $STAGE1,
			"stage2": $STAGE2
		}
		EOF
		mv "$JSON_FILE.tmp" "$JSON_FILE"
	fi
	sleep 0.1
done
