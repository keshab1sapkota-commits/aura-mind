import re

from .config import LAB


def allowed(path):
    if not re.fullmatch(r"(wiki|projects|board)/[A-Za-z0-9 _-]+\.md", path):
        return False
    p = LAB / path
    try:
        for part in (LAB, p.parent, p):
            info = part.lstat()
            if part.is_symlink() or getattr(info, "st_file_attributes", 0) & 1024:
                return False
        return (
            p.is_file()
            and info.st_nlink == 1
            and info.st_size <= 65536
            and p.resolve().is_relative_to(LAB.resolve())
        )
    except OSError:
        return False
