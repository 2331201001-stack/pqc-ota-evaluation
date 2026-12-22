#!/bin/sh
# Downloads the public release binaries into ./fw and ./wled
set -u
mkdir -p fw wled
for v in 13.4.0 14.0.0 14.1.0 14.2.0 14.3.0 14.4.1 14.5.0 14.6.0; do
  for f in tasmota.bin tasmota32.bin; do
    curl -sfL -o fw/${v}_$f https://github.com/arendst/Tasmota/releases/download/v$v/$f || echo "missing $v $f"
  done
done
for v in 0.14.0 0.14.1 0.14.2 0.14.3 0.14.4 0.15.0 0.15.1 0.15.2 0.15.3; do
  for t in ESP8266 ESP32; do
    curl -sfL -o wled/${v}_$t https://github.com/wled/WLED/releases/download/v$v/WLED_${v}_$t.bin || { rm -f wled/${v}_$t; echo "missing $v $t"; }
  done
done
