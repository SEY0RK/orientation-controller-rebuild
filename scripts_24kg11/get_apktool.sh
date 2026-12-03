#!/usr/bin/env bash
set -euo pipefail
curl -L --fail -o apktool.jar https://github.com/iBotPeaches/Apktool/releases/download/v2.9.3/apktool_2.9.3.jar
java -jar apktool.jar --version
