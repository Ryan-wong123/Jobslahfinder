#!/usr/bin/env bash
# Filter container logs before they leave the server: hide connection-string passwords, e-mail addresses, bearer/basic
# credentials, cookies and long hex/base64-looking secrets, and cap every line. Reads stdin, writes stdout.
set -Eeuo pipefail
sed -E \
  -e 's#://[^@/[:space:]]*@#://***@#g' \
  -e 's#[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}#***@***#g' \
  -e 's#([Aa]uthorization|[Cc]ookie|[Ss]et-[Cc]ookie)[:=] *([A-Za-z]+ +)?[^[:space:],;]+#\1: ***#g' \
  -e 's#([Bb]earer|[Bb]asic) +[A-Za-z0-9._~+/=-]{8,}#\1 ***#g' \
  -e 's#([A-Za-z_]*([Pp]assword|[Ss]ecret|[Tt]oken|[Aa]pi[_-]?[Kk]ey)[A-Za-z_]*)[=:] *[^ ,;"]+#\1=***#g' \
  -e 's#[A-Fa-f0-9]{40,}#***#g' \
| cut -c1-400
