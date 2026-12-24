#!/usr/bin/env sh
# Check a SkyQuery export with STILTS, the command-line tool built on STIL
# (the table I/O library that TOPCAT uses).
#
#   scripts/verify_with_stilts.sh path/to/bundle_dir [path/to/stilts.jar]
#
# Download STILTS from https://www.star.bris.ac.uk/~mbt/stilts/ (needs Java 8+).
set -eu
DIR=${1:?usage: verify_with_stilts.sh BUNDLE_DIR [STILTS_JAR]}
JAR=${2:-stilts.jar}
S="java -jar $JAR"

$S -version | sed -n 2,4p
echo "== votlint: VOTable validator (no output means no problems) =="
$S votlint "$DIR/results.vot"
echo "== VOTable column metadata =="
$S tpipe in="$DIR/results.vot" cmd='meta Name Class Units UCD CoosysSystem CoosysEpoch' omode=out ofmt=text
echo "== null counts (VOTable / FITS / CSV) =="
for f in "$DIR/results.vot" "$DIR/results.fits"; do
  $S tpipe in="$f" cmd='keepcols "source_id parallax"; stats Name NGood NBad' omode=out ofmt=text | tail -4
done
$S tpipe in="$DIR/results.csv" ifmt=csv cmd='keepcols "source_id parallax"; stats Name NGood NBad' omode=out ofmt=text | tail -4
echo "== first identifiers in each format (must be identical) =="
for spec in "$DIR/results.vot" "$DIR/results.fits" "$DIR/results.csv ifmt=csv"; do
  # shellcheck disable=SC2086
  $S tpipe in=$spec cmd='keepcols source_id; head 3' omode=out ofmt=csv-noheader | tr '\n' ' '
  echo
done
