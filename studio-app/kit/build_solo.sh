#!/bin/bash
# build_solo.sh <landscape|shorts> : one character, one full-frame panel. Env: STORY (json), NAME (out stem), FIRST/LAST (frame range for a quick test), TYPE (end line), MUSIC (mp3), MSS (music start s)
set -e; cd "$(dirname "$0")"; F=$1; STORY=${STORY:-ep2_small_achievement.json}; NAME=${NAME:-ep2}; TRK=${TRK:-full_me}; M=char_master_flatcap_s72.png
SET=$(python3 -c "import json;print(json.load(open('$STORY')).get('set','plain'))"); TYPE=${TYPE:-"Start somewhere."}; MUSIC=${MUSIC:-/mnt/user-data/uploads/060472dc-atlasaudio-inspirational-636499.mp3}; MSS=${MSS:-45}
N=$(python3 -c "import json;print(len(json.load(open('$TRK/track.json'))))"); FIRST=${FIRST:-0}; LAST=${LAST:-$N}
if [ $F = landscape ]; then W=1920; H=1080; S=1.05; GF=0.80; BW=99; BH=70; TCY=972; TSC=1.35; else W=1080; H=1920; S=1.38; GF=0.78; BW=131; BH=92; TCY=1740; TSC=1.1; fi
read SC CEN < <(python3 - <<P
import json
t=json.load(open('$TRK/track.json')); xs=[f['root'][0] for f in t]; mx=(min(xs)+max(xs))/2; gy0=max(f['feetL'][1] for f in t)
S=$S; gy=$GF*$H; cx=($W/2-mx*S)/(1-S); cy=(gy-gy0*S)/(1-S); print(S, '%.2f,%.2f'%(cx,cy))
P
)
OUT=ds_${NAME}_$F; rm -rf $OUT
H1=$(( (FIRST+LAST)/2 ))
(PW=$W PH=$H BGC=255,0,255 SCALE=$SC CENTER=$CEN STYLE=${STYLE:-round} HEADS=${HEADS:-heads_ep2} HS=${HS:-0.8} VARIANT='{"shirt":[226,150,62]}' TORSO=${TORSO:-1.5} python3 draw_exact.py $TRK/track.json $M heads $OUT $FIRST $H1 1.25 $TRK/plan.json &
 PW=$W PH=$H BGC=255,0,255 SCALE=$SC CENTER=$CEN STYLE=${STYLE:-round} HEADS=${HEADS:-heads_ep2} HS=${HS:-0.8} VARIANT='{"shirt":[226,150,62]}' TORSO=${TORSO:-1.5} python3 draw_exact.py $TRK/track.json $M heads ${OUT}_b $H1 $LAST 1.25 $TRK/plan.json & wait)
cp ${OUT}_b/*.png $OUT/ 2>/dev/null; cp ${OUT}_b/front/*.png $OUT/front/; cp ${OUT}_b/track_draw.json $OUT/track_draw_b.json
ffmpeg -y -loglevel error -framerate 24 -start_number $FIRST -i $OUT/%04d.png -frames:v $((LAST-FIRST)) -c:v libx264 -pix_fmt yuv444p -crf 0 -preset veryfast raw_${NAME}_$F.mp4
python3 -I overlay.py raw_${NAME}_$F.mp4 $TRK/plan.json $OUT/track_draw.json ov_${NAME}_$F.mp4 --w $W --h $H --fps 24 --bw $BW --bh $BH --key 255,0,255 --front $OUT/front --set $SET --theme clutter --first $FIRST | tail -1
if [ -n "$TEST" ]; then echo test done ov_${NAME}_$F.mp4; exit 0; fi
DUR=$(python3 -c "print(($LAST-$FIRST)/24.0)"); TS=$(python3 -c "print(round($DUR-3.6,1))")
TY_CY=$TCY TY_SC=$TSC python3 typing_overlay.py ov_${NAME}_$F.mp4 typed_${NAME}_$F.mp4 "$TYPE" $TS 11 $W $H
python3 logo_card.py logo_${NAME}_$F.mp4 $W $H
printf "file 'typed_${NAME}_$F.mp4'\nfile 'logo_${NAME}_$F.mp4'\n" > list_${NAME}_$F.txt; ffmpeg -y -loglevel error -f concat -safe 0 -i list_${NAME}_$F.txt -c copy fin_${NAME}_$F.mp4
TOT=$(python3 -c "print(round($DUR+2,2))")
ffmpeg -y -loglevel error -i fin_${NAME}_$F.mp4 -ss $MSS -i $MUSIC -filter_complex "[1:a]atrim=0:$TOT,asetpts=N/SR/TB,volume=0.45,afade=t=in:d=1.2,afade=t=out:st=$(python3 -c "print(round($TOT-3,1))"):d=3[a]" -map 0:v -map "[a]" -c:v copy -c:a aac -b:a 192k -t $TOT ${NAME}_$F.mp4
echo finished ${NAME}_$F.mp4
