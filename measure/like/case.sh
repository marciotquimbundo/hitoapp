#!/bin/bash
# case.sh NAME: base and head on the same runner, interleaved
set -uo pipefail; cd "$(dirname "$0")"; mkdir -p ../../results; O=../../results/$1.txt
run() { for v in $3; do node bench.mjs "{\"variant\":\"$v\",$2}" | tee -a $O; done; }
rounds() { for i in $(seq $1); do [ $((i % 2)) = 1 ] && run x "$2" "base head" || run x "$2" "head base"; done; }
case $1 in
  library-desktop) rounds 4 '"page":"library","n":100';;
  player100-phone) rounds 2 '"page":"library","n":100,"cpu":4,"w":390,"opens":1,"sheet":true';;
  playlist1000-desktop) rounds 2 '"n":1000,"opens":5';;
  player1000-phone) rounds 2 '"n":1000,"opens":1,"cpu":4,"w":390,"sheet":true';;
  playlist10000-desktop) rounds 2 '"n":10000,"opens":3,"nets":["none"]'; rounds 1 '"n":10000,"opens":1,"nets":["4g"],"offline":false';;
  player10000-phone) rounds 1 '"n":10000,"opens":1,"nets":["none","4g"],"cpu":4,"w":390,"sheet":true';;
  behave) for v in base head; do node behave.mjs $v | tee -a $O; done;;
esac
[ $1 = behave ] || node sum.mjs $O | tee ../../results/$1.summary.txt
