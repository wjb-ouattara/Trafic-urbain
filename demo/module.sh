#!/bin/bash
# module.sh run|check|stop <python module> : one program of the demo, in WSL. Its number is kept in data/demo/.
file=data/demo/$2.pid
running() { { tr '\0' ' ' < "/proc/$(cat "$file")/cmdline"; } 2>/dev/null | grep -qF -- "-m $2 "; }
case $1 in
    run)
        mkdir -p data/demo
        # the first predictions come after 30 simulated minutes: 3 minutes at this speed
        export SCENARIO=${SCENARIO-scenarios/morning_demo.yaml} SPEED=${SPEED:-10} PAUSED=${PAUSED:-1}
        echo $$ > "$file"                    # exec keeps the same number
        # also kept in a file, where the control centre looks for errors
        exec > >(exec tee -i "data/demo/$2.log") 2>&1
        PYTHONUNBUFFERED=1 exec .venv/bin/python -m "$2" ;;
    check) running "$@" ;;
    stop)
        running "$@" || exit 0
        kill -INT "$(cat "$file")"
        for _ in $(seq 30); do running "$@" || { rm -f "$file"; exit 0; }; sleep 0.5; done
        exit 1 ;;
esac
