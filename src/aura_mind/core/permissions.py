def require_write():
    raise PermissionError("This release is read-only.")
