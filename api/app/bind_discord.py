"""Operator CLI: bind the configured bot service token to one existing workspace."""
import os
import sys
from uuid import UUID
from app.workspaces import registry, digest


def main():
    if len(sys.argv)!=2:
        raise SystemExit('Usage: python -m app.bind_discord WORKSPACE_UUID')
    wid=UUID(sys.argv[1])
    token=os.getenv('BOT_API_TOKEN','')
    if not token:raise SystemExit('Set BOT_API_TOKEN first.')
    with registry() as conn:
        if not conn.execute('SELECT id FROM public.workspaces WHERE id=%s',(wid,)).fetchone():
            raise SystemExit('Workspace not found.')
        conn.execute('INSERT INTO public.service_tokens VALUES (%s,%s) ON CONFLICT(token_hash) DO UPDATE SET workspace_id=EXCLUDED.workspace_id',(digest(token),wid))
    print('Discord bot bound to the selected workspace. No token was printed.')


if __name__=='__main__': main()
