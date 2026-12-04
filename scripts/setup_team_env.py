"""Populate missing internal tokens without replacing user credentials."""
from pathlib import Path
import secrets

root=Path(__file__).resolve().parents[1]
path=root/'.env'
text=path.read_text() if path.exists() else (root/'.env.example').read_text()
lines=text.splitlines()
for key in ('WORKER_API_TOKEN','BOT_API_TOKEN','DISCORD_PAIRING_CODE'):
    found=False
    for i,line in enumerate(lines):
        if line.startswith(key+'='):
            if not line.split('=',1)[1].strip(): lines[i]=key+'='+secrets.token_urlsafe(40)
            found=True
            break
    if not found:lines.append(key+'='+secrets.token_urlsafe(40))
path.write_text('\n'.join(lines)+'\n')
path.chmod(0o600)
print('.env ready. Internal tokens created only where missing; secrets not printed.')
