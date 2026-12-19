#!/usr/bin/env bash
# Headless demo: (1) closed loop through the unmodified server launch.py with the
# README settings (IBVSFEPropPS, lmbda_ps 0.01) and docker/fake_unity_client.py in
# place of Unity; (2) s-IBVS vs pp-IBVS on 20 hemisphere starts (Table I analogue).
# Outputs (JSON) go to $OUT_DIR (default: a new temporary directory).
set -u
cd /hannes/Python
OUT_DIR="${OUT_DIR:-$(mktemp -d)}"
export OUT_DIR
N_ITERS="${N_ITERS:-400}"
echo "[demo] outputs in $OUT_DIR"

# README step 0: vservo_name IBVSFEPropPS, lmbda_ps 0.01 (copy of the submodule config)
CONF="$OUT_DIR/conf_readme.yaml"
sed -e 's/^vservo_name: FourPointsIBVS/vservo_name: IBVSFEPropPS/' \
    -e 's/^  lmbda_ps: 0.5/  lmbda_ps: 0.01/' libs/visual-servoing/configs/conf.yaml > "$CONF"
grep -E '^vservo_name|^  lmbda_ps' "$CONF"

python src/socket/server/launch.py --vservo_config "$CONF" --n_iters "$N_ITERS" &
SERVER=$!
python /hannes/docker/fake_unity_client.py --vservo_config "$CONF" --n_iters "$N_ITERS"
RC1=$?
wait "$SERVER"
RCS=$?
echo "[demo] server exit code $RCS"

python /hannes/docker/table1_sim.py "$@"
RC2=$?

if [ "$RC1" -eq 0 ] && [ "$RCS" -eq 0 ] && [ "$RC2" -eq 0 ]; then
    echo "[demo] RESULT: PASS"
else
    echo "[demo] RESULT: FAIL (client=$RC1 server=$RCS table1=$RC2)"
    exit 1
fi
