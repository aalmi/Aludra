#!/bin/sh
# Records the real display for the website and makes short looping videos and still pictures.
#
# Usage: website/tools/videos.sh [language ...]   (needs Docker, about five minutes a language)
#
# Runs in the tools container of the display (display/tools/container.sh): builds the display,
# starts the mock service with its example data, and records the scenes of
# website/tools/record/RecordCase.qml in a headless Wayland compositor with software rendering,
# once in every language of the website. The renderer is slower than the device: it grabs about
# 8 to 20 frames a second. Every frame carries the time it was taken, and ffmpeg places it at that
# time in a video of steady 30 frames a second, so clock, crossfades and bars move at their real
# speed (with a few repeated frames). The end of each video fades into its beginning, so it loops
# without a jump. One language after the other is recorded, encoded and its frames removed (a
# language takes over a gigabyte of frames). Without arguments every language of the website.
#
# Writes per language website/assets/video/<language>/<name>-<width>.mp4 (H.264) and .webm (AV1),
# and the first frame of the widest as website/assets/img/<language>/<name>-poster-<width>.webp. The
# caption close-up as a still picture, website/assets/img/<language>/caption-<width>.webp. And the
# still pictures of website/tools/record/tst_stills.qml (pairing by QR code, the question about an
# update, the dock as dock-poster-1280) as website/assets/img/<language>/<view>-<width>.webp. Only example data, no device involved.
set -eu

if [ "${1:-}" != "--inside" ]; then
    here=$(cd "$(dirname "$0")" && pwd)
    repo=$(cd "$here/../.." && pwd)
    "$repo/display/tools/container.sh" sh /work/website/tools/videos.sh --inside "$@"
    exit 0
fi

# shellcheck source=../../display/tools/lib.sh
. /work/display/tools/lib.sh
repo=/work
record=/work/website/tools/record
work=/work/display/build/web-video
video=/work/website/assets/video
img=/work/website/assets/img
loop_s=0.6
# The languages of the website (website/src/site.json), or those given.
shift
languages=${*:-de en es it fr ar}
mkdir -p "$work" "$video" "$img"

# Records scenes: <file of the shape> <screen> <scale> <folder> <scene ...>. A scene that does not
# finish is named in unfinished. The other scenes are still recorded and encoded, and the script
# fails at the end, so that no cut-off video goes onto the website unnoticed.
unfinished=""
take() {
    file=$1 screen=$2 scale=$3 dir=$4
    shift 4
    for scene in "$@"; do
        mkdir -p "$work/$dir/frames/$scene"
        QT_SCALE_FACTOR=$scale ALUDRA_SCREEN=$screen in_cage "$work/$dir" \
            "$build_dir/aludra-display-tests" -silent -input "$record/$file" \
            "Record::test_scene:$scene" || unfinished="$unfinished $dir/$scene"
    done
}

# The list for ffmpeg's concat input: each frame shown until the next one was taken.
frame_list() {
    previous=""
    for frame in $(find "$1" -maxdepth 1 -name "*.png" -exec basename {} \; | sort); do
        at=${frame#*_}
        at=${at%.png}
        if [ -n "$previous" ]; then
            echo "file '$1/$previous'"
            echo "duration $(awk -v a="$at" -v b="$last" 'BEGIN { printf "%.3f", (a - b) / 1000 }')"
        fi
        previous=$frame
        last=$at
    done
    echo "file '$1/$previous'"
}

# Makes one looping video in several widths, the widest first: <frames> <language> <name>
# <crop or "none"> <width ...>. Only the widest gets a poster: the pages show that one for every width.
encode() {
    frames=$1 language=$2 name=$3 crop=$4
    shift 4
    video_dir="$video/$language" img_dir="$img/$language"
    mkdir -p "$video_dir" "$img_dir"
    frame_list "$frames" >"$work/$name.txt"
    crop_filter=""
    [ "$crop" = none ] || crop_filter="crop=$crop,"
    ffmpeg -loglevel error -y -f concat -safe 0 -i "$work/$name.txt" \
        -vf "${crop_filter}fps=30,format=yuv444p" -c:v ffv1 "$work/$name.mkv"
    length=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$work/$name.mkv")
    offset=$(awk -v t="$length" -v f="$loop_s" 'BEGIN { printf "%.3f", t - 2 * f }')
    poster=$1
    for width in "$@"; do
        loop="[0:v]split[a][b];[a]trim=start=$loop_s,setpts=PTS-STARTPTS,fps=30[x];[b]trim=end=$loop_s,setpts=PTS-STARTPTS,fps=30[y];[x][y]xfade=transition=fade:duration=$loop_s:offset=$offset,scale=$width:-2:flags=lanczos,format=yuv420p"
        ffmpeg -loglevel error -y -i "$work/$name.mkv" -filter_complex "$loop" -an \
            -c:v libx264 -preset slow -crf 27 -profile:v high -movflags +faststart \
            "$video_dir/$name-$width.mp4"
        ffmpeg -loglevel error -y -i "$work/$name.mkv" -filter_complex "$loop" -an \
            -c:v libsvtav1 -preset 6 -crf 40 "$video_dir/$name-$width.webm"
    done
    ffmpeg -loglevel error -y -i "$video_dir/$name-$poster.mp4" -frames:v 1 -c:v libwebp -quality 82 \
        "$img_dir/$name-poster-$poster.webp"
}

# Records one language and makes its videos and pictures, then removes its frames.
record_language() {
    language=$1
    take tst_record.qml 1280x800 1 landscape home-"$language" weather-"$language" news-"$language" \
        sky-"$language" earth-"$language"
    take tst_record_portrait.qml 800x1280 1 portrait home-"$language"
    take tst_record.qml 2560x1600 2 double home-"$language"
    mkdir -p "$work/stills/shots"
    for still in settings-pairing-link dialog-update home-controls; do
        ALUDRA_SCREEN=1280x800 in_cage "$work/stills" "$build_dir/aludra-display-tests" -silent \
            -input "$record/tst_stills.qml" "Stills::test_views:$still-$language" \
            || unfinished="$unfinished stills/$still-$language"
    done
    encode "$work/landscape/frames/home-$language" "$language" home none 1280
    encode "$work/portrait/frames/home-$language" "$language" home-portrait none 800 400
    for scene in weather news sky earth; do
        encode "$work/landscape/frames/$scene-$language" "$language" "$scene" none 1280 640
    done
    # Close-ups from the recording at twice the size: the running clock, and the first photo with
    # its caption as a still picture.
    double="$work/double/frames/home-$language"
    encode "$double" "$language" clock 760:330:1800:36 760
    first=$(find "$double" -maxdepth 1 -name "*.png" -exec basename {} \; | sort | head -n 1)
    for width in 1600 800; do
        ffmpeg -loglevel error -y -i "$double/$first" \
            -vf "crop=1668:756:28:600,scale=$width:-2:flags=lanczos" -c:v libwebp -quality 84 \
            "$img/$language/caption-$width.webp"
    done
    # The still pictures of the settings and the question, whole screens.
    for still in settings-pairing-link dialog-update; do
        for width in 1280 640; do
            ffmpeg -loglevel error -y -i "$work/stills/shots/landscape-$still-$language.png" \
                -vf "scale=$width:-2:flags=lanczos" -c:v libwebp -quality 82 \
                "$img/$language/$still-$width.webp"
        done
    done
    # The dock after a tap, over the photo, as a still picture.
    ffmpeg -loglevel error -y -i "$work/stills/shots/landscape-home-controls-$language.png" \
        -c:v libwebp -quality 82 "$img/$language/dock-poster-1280.webp"
    rm -rf "$work"/*/frames/*-"$language" "$work"/stills/shots/*-"$language".png
}

rm -rf "${work:?}"/*
build_programs
test_environment
# The test program loads files only from allowed folders. The scenes lie here.
export ALUDRA_TESTS="$ALUDRA_TESTS:$record"
start_mock
trap stop_mock EXIT
for language in $languages; do
    record_language "$language"
done
du -sh "$video"/* "$img"/*
if [ -n "$unfinished" ]; then
    echo "error: these scenes did not finish, their videos are cut off:$unfinished" >&2
    exit 1
fi
