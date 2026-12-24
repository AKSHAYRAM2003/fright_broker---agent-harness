"""What is wrong with the app itself, for the owner: backups, disk space, and errors inside the program."""
import shutil

from fastapi import Depends

ROOM = 10**9  # bytes that should stay free


def problems(data, backups) -> list[str]:
    found = backups.problems() if backups else []
    free = shutil.disk_usage(data).free
    if free < ROOM:
        found.append(f"The disk is almost full: {free / 1e9:.1f} GB left. When it is full, nothing can be saved. Free some space.")
    return found


def add_routes(api, owner, data, backups, errors, vault):
    @api.get("/system")
    def system(user=Depends(owner)):
        return {"problems": problems(data, backups), "backup": backups.state() if backups else None, "encrypted": bool(vault),
                "errors": errors.recent() if errors else []}
