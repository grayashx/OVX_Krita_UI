#!/usr/bin/env bash
# Resumable, parallel segmented download of the Krita source tarball.
# Weak wifi gives ~6 KB/s per connection here, so the file is fetched as N
# independent byte ranges concurrently and concatenated at the end.
# Re-running resumes: finished segments are skipped, partial ones continue.
set -uo pipefail

URL="${URL:-https://download.kde.org/stable/krita/6.0.4.1/krita-6.0.4.1.tar.xz}"
OUT="${1:-krita-6.0.4.1.tar.xz}"
SIZE="${SIZE:-206798592}"
PARTS="${PARTS:-6}"

DIR="$(dirname "$OUT")/.parts.$(basename "$OUT")"
mkdir -p "$DIR"
seg=$(( (SIZE + PARTS - 1) / PARTS ))

fetch_part() {
    local i="$1" start="$2" end="$3" want="$4" f="$DIR/p$i"
    while :; do
        local have
        have=$(stat -c%s "$f" 2>/dev/null || echo 0)
        [ "$have" -ge "$want" ] && return 0
        : > "$f.tmp"
        if curl -sL --connect-timeout 15 --max-time 300 \
                -r "$((start + have))-$end" "$URL" -o "$f.tmp"; then
            cat "$f.tmp" >> "$f"
        else
            cat "$f.tmp" >> "$f"          # keep whatever arrived
        fi
        rm -f "$f.tmp"
        local after
        after=$(stat -c%s "$f" 2>/dev/null || echo 0)
        # server ignored the Range header -> we got the whole file, keep only our slice
        if [ "$after" -gt "$want" ]; then
            truncate -s "$want" "$f"
        fi
        echo "$(date +%T) part $i: $after/$want" >> "$DIR/progress.log"
        sleep 2
    done
}

for i in $(seq 0 $((PARTS - 1))); do
    start=$(( i * seg ))
    end=$(( start + seg - 1 ))
    [ "$end" -ge "$SIZE" ] && end=$(( SIZE - 1 ))
    fetch_part "$i" "$start" "$end" "$(( end - start + 1 ))" &
done
wait

: > "$OUT"
for i in $(seq 0 $((PARTS - 1))); do cat "$DIR/p$i" >> "$OUT"; done

echo "assembled $(stat -c%s "$OUT") bytes (expected $SIZE)"
if xz -t "$OUT"; then
    echo "ARCHIVE VALID"
    rm -rf "$DIR"
else
    echo "ARCHIVE INCOMPLETE - re-run this script to resume"
    exit 1
fi
