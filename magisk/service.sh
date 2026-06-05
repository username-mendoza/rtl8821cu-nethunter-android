#!/system/bin/sh
MODDIR="${0%/*}"
KO="$MODDIR/system/vendor/lib/modules/5.4-gki/8821cu.ko"
LOG="/data/local/tmp/8821cu_load.log"

until [ "$(getprop sys.boot_completed)" = "1" ]; do
    sleep 2
done

echo "service.sh started at uptime=$(cat /proc/uptime | cut -d' ' -f1)" > "$LOG"

if grep -q "^8821cu " /proc/modules 2>/dev/null; then
    echo "module already loaded" >> "$LOG"
else
    insmod "$KO" 2>&1 | tee -a "$LOG"
    echo "insmod exit=$?" >> "$LOG"
fi

grep 8821 /proc/modules >> "$LOG" 2>&1
