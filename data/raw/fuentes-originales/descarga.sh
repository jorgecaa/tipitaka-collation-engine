#!/bin/bash
# Paso 0: cada fuente, descargada de su origen, en su última versión (2026-11-02).
set -u
cd "$(dirname "$0")"
date -Iseconds > FECHA
sclone() {  # url carpeta rutas...
  local url=$1 dir=$2; shift 2
  rm -rf "$dir"
  git clone -q --filter=blob:none --sparse --depth 1 "$url" "$dir" && git -C "$dir" sparse-checkout set "$@" \
    && echo "$dir $(git -C "$dir" log -1 --format='%H %cI')" || echo "$dir FALLO"
}
sclone https://github.com/VipassanaTech/tipitaka-xml.git vri romn &
sclone https://github.com/pathnirvana/tipitaka.lk.git bjt public/static/text &
sclone https://github.com/suttacentral/bilara-data.git ms root/pli/ms html/pli/ms &
sclone https://github.com/jorgecaa/tipitaka.rte.git tipitaka.rte txt Canonical &
( mkdir -p gretil && curl -sSL --max-time 1200 -o gretil/2_pali.zip https://gretil.sub.uni-goettingen.de/gretil/2_pali.zip \
  && (cd gretil && unzip -q -o 2_pali.zip) && echo "gretil $(sha256sum gretil/2_pali.zip | cut -c1-16) $(ls -la --time-style=+%F gretil/2_pali.zip | awk '{print $5}') bytes" || echo "gretil FALLO" ) &
wait
